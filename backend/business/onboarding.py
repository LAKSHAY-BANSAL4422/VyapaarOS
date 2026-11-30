import csv
import io
import re

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Business, BusinessSetup
from .views import BusinessProfile


class SetupFields(serializers.ModelSerializer):
    fiscal_start_month = serializers.IntegerField(min_value=1, max_value=12)
    opening_cash = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=0)
    currency = serializers.ChoiceField(choices=["INR", "USD", "EUR", "GBP", "AED"])
    gst_registered = serializers.BooleanField(required=True)

    class Meta:
        model = BusinessSetup
        exclude = ["id", "business"]

    def validate(self, attrs):
        gstin = attrs.get("gstin", "").upper()
        if attrs["gst_registered"] and not re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]", gstin):
            raise serializers.ValidationError({"gstin": "Enter a 15-character GSTIN in the expected format."})
        attrs["gstin"] = gstin if attrs["gst_registered"] else ""
        for field in ["inventory", "customers", "suppliers"]:
            value = attrs.get(field, "")
            if not value:
                continue
            columns = ["name", "quantity"] if field == "inventory" else ["name", "phone"]
            try:
                if len(value) > 100_000:
                    raise ValueError("Use a CSV under 100,000 characters.")
                rows = csv.reader(io.StringIO(value.lstrip("\ufeff")), strict=True)
                if next(rows, None) != columns:
                    raise ValueError("Expected CSV header: " + ",".join(columns))
                count = 0
                for count, row in enumerate(rows, 1):
                    if len(row) != 2 or not row[0].strip() or count > 1000:
                        raise ValueError(f"Check data row {count}. Supply two columns, a name and up to 1,000 rows.")
                    if field == "inventory" and not re.fullmatch(r"[0-9]{1,12}(\.[0-9]{1,3})?", row[1].strip()):
                        raise ValueError(f"Enter a nonnegative quantity with up to three decimal places on data row {count}.")
                if count == 0:
                    raise ValueError("Include at least one data row.")
            except (ValueError, csv.Error) as error:
                raise serializers.ValidationError({field: str(error)}) from error
        return attrs


@never_cache
@api_view(["GET", "POST", "PUT"])
@transaction.atomic
def setup(request, business_id=None):
    creating = business_id is None
    if (creating and request.method != "POST") or (not creating and request.method == "POST"):
        return Response(status=405)
    business = None
    if not creating:
        records = Business.objects.select_for_update().filter(owner=request.user, public_demo=False)
        business = get_object_or_404(records, pk=business_id)
    if request.method == "GET":
        details = getattr(business, "setup", None)
        return Response({**BusinessProfile(business).data, **(SetupFields(details).data if details else {})})

    profile = BusinessProfile(business, data=request.data)
    fields = SetupFields(data=request.data)
    profile.is_valid(raise_exception=True)
    fields.is_valid(raise_exception=True)
    if business and hasattr(business,"openingimport"):
        for key in ("inventory","customers","suppliers"):
            if fields.validated_data.get(key,"") != getattr(business.setup,key):
                return Response({key:"These opening records have already been imported."},status=400)
    if business and business.entry_set.exists():
        changed = [key for key in ("currency", "opening_cash", "opening_bank")
                   if fields.validated_data[key] != getattr(business.setup, key)]
        if changed:
            return Response({key: "Opening balances and currency are fixed after posting begins." for key in changed}, status=400)
    business = profile.save(owner=request.user)
    BusinessSetup.objects.update_or_create(business=business, defaults=fields.validated_data)
    return Response({"id": business.pk}, status=201 if creating else 200)
