from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json

from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .batches import move_stock
from .commerce import FINANCE, ZERO, access, money, post, require
from .commerce_models import Entry, Posting, Product, StockLine


class ReturnItem(serializers.Serializer):
    line = serializers.IntegerField(min_value=1)
    quantity = serializers.DecimalField(max_digits=15, decimal_places=3, min_value=Decimal(".001"))


class ReturnForm(serializers.Serializer):
    request_id = serializers.UUIDField()
    reason = serializers.CharField(max_length=250)
    refund_account = serializers.ChoiceField(choices=["cash","bank"])
    lines = ReturnItem(many=True, allow_empty=False, max_length=100)
    expected_credit = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    expected_total = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)


def allocated(amount, previous, quantity, original_quantity):
    # Cumulative rounding makes the last return consume the exact remaining cents.
    return money(amount*(previous+quantity)/original_quantity) - money(amount*previous/original_quantity)


def return_line(note, original, quantity, legs):
    previous = original.returns.filter(entry__reversal__isnull=True).aggregate(total=Sum("quantity"))["total"] or ZERO
    if previous+quantity > original.quantity:
        raise ValidationError(f"Return quantity exceeds the remaining quantity for {original.name}.")
    def portion(amount):
        return allocated(amount,previous,quantity,original.quantity)
    product = Product.objects.get(pk=original.product_id)
    selling = note.kind=="sale return"
    net, tax = portion(original.subtotal), portion(original.gst_amount)
    if selling:
        cost = portion(original.stock_cost)
        legs["sales"] += net
        legs["cost of sales"] -= cost
    else:
        if quantity > product.quantity:
            raise ValidationError(f"Insufficient stock to return {original.name} to the supplier.")
        cost = money(product.stock_value * quantity / product.quantity)
        legs["cost of sales"] += cost-net
    stock_change = cost if selling else -cost
    legs["inventory"] += stock_change
    sign = 1 if selling else -1
    prefix = "output " if selling else "input "
    if note.tax_treatment=="interstate":
        legs[prefix+"IGST"] += sign*tax
    elif tax:
        before_tax = money(original.gst_amount*previous/original.quantity)
        central = money((before_tax+tax)/2)-money(before_tax/2)
        legs[prefix+"CGST"] += sign*central
        legs[prefix+("UTGST" if note.tax_treatment=="ut" else "SGST")] += sign*(tax-central)
    move_stock(product,original.batch,sign*quantity,stock_change)
    StockLine.objects.create(entry=note, original_line=original, returned_before=previous, product=product, batch=original.batch,
                             name=original.name, quantity=quantity, unit_price=original.unit_price, discount=portion(original.discount),
                             subtotal=net, gst_rate=original.gst_rate, gst_amount=tax, inclusive=original.inclusive, stock_cost=cost)
    return net+tax


@api_view(["POST"])
@transaction.atomic
def return_goods(request, pk, entry_id):
    business, role = access(request, pk, lock=True)
    require(role, FINANCE)
    original = get_object_or_404(Entry, business=business, pk=entry_id, kind__in=["sale","purchase"])
    form = ReturnForm(data=request.data)
    form.is_valid(raise_exception=True)
    data = form.validated_data
    expected = data.pop("expected_credit",None)
    expected_total = data.pop("expected_total",None)
    fingerprint = sha256(json.dumps([entry_id,data], sort_keys=True, default=str).encode()).hexdigest()
    selling = original.kind=="sale"
    account = "receivables" if selling else "payables"
    sign = 1 if selling else -1
    note = Entry.objects.filter(business=business,request_id=data["request_id"]).first()
    preview = request.query_params.get("preview")=="1"
    if note:
        if note.fingerprint!=fingerprint:
            raise ValidationError("This request ID belongs to another transaction.")
        credit = abs(note.postings.filter(account=account).aggregate(total=Sum("amount"))["total"] or ZERO)
        total = abs(note.total)
    else:
        if hasattr(original,"reversal"):
            raise ValidationError("This document has been reversed.")
        rows = data["lines"]
        by_id = original.lines.select_related("batch").in_bulk([row["line"] for row in rows])
        if len(by_id)!=len(rows):
            raise ValidationError("Each returned line must belong to this document and appear once.")
        note = Entry.objects.create(business=business, actor=request.user, reference=original, kind=original.kind+" return",
                request_id=data["request_id"], fingerprint=fingerprint, date=timezone.localdate(), total=0,
                business_name=original.business_name, currency=original.currency, contact=original.contact,
                contact_name=original.contact_name, memo=data["reason"], settlement_method=data["refund_account"],
                tax_treatment=original.tax_treatment, tax_version=original.tax_version, seller_address=original.seller_address,
                seller_gstin=original.seller_gstin,buyer_address=original.buyer_address,buyer_gstin=original.buyer_gstin)
        legs = defaultdict(Decimal)
        total = sum(return_line(note,by_id[row["line"]],row["quantity"],legs) for row in rows)
        due = Posting.objects.filter(Q(entry=original)|Q(entry__reference=original),account=account).aggregate(total=Sum("amount"))["total"] or ZERO
        credit = min(total,max(ZERO,sign*due))
        if not preview and (expected!=credit or expected_total!=total):
            raise ValidationError("Review the current credit and refund amounts before posting.")
        legs[account] -= sign*credit
        legs[data["refund_account"]] -= sign*(total-credit)
        note.total = -total
        note.save(update_fields=["total"])
        post(note,legs)
    result = {"total":str(money(total)), "credit":str(money(credit)), "refund":str(money(total-credit))}
    if preview:
        transaction.set_rollback(True)
    else:
        result["id"] = note.pk
    return Response(result)
