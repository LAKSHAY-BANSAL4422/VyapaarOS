import csv
import io
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response
from .commerce import FINANCE, access, require
from .commerce_models import BankRow, Posting


class RowForm(serializers.Serializer):
    reference=serializers.CharField(max_length=120)
    date=serializers.DateField()
    amount=serializers.DecimalField(max_digits=16,decimal_places=2)


@never_cache
@api_view(["GET","POST"])
@transaction.atomic
def bank(request,pk):
    business,role=access(request,pk,lock=request.method=="POST")
    require(role,FINANCE)
    rows=BankRow.objects.filter(business=business)
    legs=Posting.objects.filter(entry__business=business,account="bank").exclude(entry__kind="opening")
    if request.method=="GET":
        return Response({"rows":[{"id":r.pk,"ref":r.bank_reference,"date":r.date,"amount":str(r.amount),"matched":r.matched_id}
                                 for r in rows.order_by("-date","-id")[:500]],
                         "legs":[{"id":r.pk,"doc":r.entry_id,"date":r.entry.date,"amount":str(r.amount)}
                                 for r in legs.filter(bankrow__isnull=True).select_related("entry").order_by("-entry_id")[:1000]]})
    if "csv" in request.data:
        text=serializers.CharField(max_length=200000).run_validation(request.data["csv"])
        try:
            reader=csv.DictReader(io.StringIO(text.lstrip("\ufeff")),strict=True)
            if reader.fieldnames!=["reference","date","amount"]:
                raise serializers.ValidationError("Expected columns: reference,date,amount.")
            count=0
            for count,row in enumerate(reader,1):
                if count>1000 or None in row:
                    raise serializers.ValidationError("Use up to 1,000 rows with exactly three columns.")
                form=RowForm(data=row)
                form.is_valid(raise_exception=True)
                data=form.validated_data
                record,created=rows.get_or_create(business=business,bank_reference=data["reference"],defaults={"date":data["date"],"amount":data["amount"]})
                if not created and (record.date!=data["date"] or record.amount!=data["amount"]):
                    raise serializers.ValidationError(f"Row {count} conflicts with the existing bank reference.")
            if not count:raise serializers.ValidationError("Add at least one statement row.")
        except csv.Error:
            raise serializers.ValidationError("Invalid CSV.")
    else:
        row=get_object_or_404(rows,pk=serializers.IntegerField().run_validation(request.data.get("row")))
        leg=get_object_or_404(legs,pk=serializers.IntegerField().run_validation(request.data.get("posting")))
        if row.matched_id==leg.pk:return Response(status=204)
        if row.matched_id or hasattr(leg,"bankrow") or row.amount!=leg.amount:
            raise serializers.ValidationError("Choose an unmatched posting with the same signed amount.")
        row.matched=leg
        row.save(update_fields=["matched"])
    return Response(status=204)
