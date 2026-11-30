from datetime import timedelta

from django.db import transaction
from django.db.models import F, Q, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .commerce import FINANCE, access, require
from .commerce_models import AlertStatus, BusinessAlert, Entry, Posting, Product, Reminder, StockBatch
from .models import Business


def current_issues(business, today):
    expiring = StockBatch.objects.filter(product__business=business,quantity__gt=0,expiry__lte=today+timedelta(days=30))
    for batch in expiring.select_related("product"):
        status = "expired" if batch.expiry<today else "expires"
        yield (f"expiry-{batch.pk}","Batch expiry",
               f"{batch.product.name} · Batch {batch.code} {status} on {batch.expiry}. {batch.quantity} {batch.product.unit} on hand.")
    for row in Product.objects.filter(business=business, quantity__lte=F("reorder_level")).values(
            "pk", "name", "quantity", "unit", "reorder_level"):
        yield (f"stock-{row['pk']}", "Stock",
               f"{row['name']} has {row['quantity']} {row['unit']} on hand. Reorder level {row['reorder_level']}.")
    for row in Reminder.objects.filter(business=business, completed=False, due__lte=today).values("pk","description","due"):
        yield f"reminder-{row['pk']}", "Reminder", f"{row['description']} · Due {row['due']}"
    overdue = Entry.objects.filter(business=business, kind__in=["sale", "purchase"], due_date__lt=today)
    postings = Posting.objects.filter(entry__business=business, account__in=["receivables", "payables"])
    totals = postings.annotate(doc=Coalesce("entry__reference_id", "entry_id")).filter(doc__in=overdue.values("pk"))
    balances = {r["doc"]:abs(r["balance"]) for r in totals.values("doc").annotate(balance=Sum("amount")).exclude(balance=0)}
    for doc in overdue.filter(pk__in=balances):
        label = doc.invoice_number or f"#{doc.pk}"
        yield (f"credit-{doc.pk}", "Collection" if doc.kind=="sale" else "Supplier payment",
               f"{doc.contact_name} · {label} · {doc.currency} {balances[doc.pk]} overdue since {doc.due_date}.")


@transaction.atomic
def refresh_alerts(business_id):
    business = Business.objects.select_for_update().get(pk=business_id)
    active = {a.source:a for a in BusinessAlert.objects.filter(business=business, resolved_at__isnull=True)}
    new, updated = [], []
    for source, category, message in current_issues(business, timezone.localdate()):
        existing = active.pop(source, None)
        if existing is None:
            new.append(BusinessAlert(business=business, source=source, category=category, message=message))
        elif existing.message != message:
            existing.message = message
            updated.append(existing)
    BusinessAlert.objects.bulk_create(new, batch_size=200)
    BusinessAlert.objects.bulk_update(updated, ["message"], batch_size=200)
    if active:
        BusinessAlert.objects.filter(business=business, pk__in=[a.pk for a in active.values()]).update(resolved_at=timezone.now())


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def alerts(request, pk):
    business, role = access(request, pk, lock=request.method=="POST")
    require(role, FINANCE)
    today = timezone.localdate()
    if request.method=="POST":
        action = serializers.ChoiceField(choices=["refresh","read","snooze","dismiss","restore"]).run_validation(request.data.get("action"))
        if action=="refresh":
            refresh_alerts(business.pk)
        else:
            identifier = serializers.IntegerField(min_value=1).run_validation(request.data.get("id"))
            alert = get_object_or_404(BusinessAlert, business=business, pk=identifier)
            status, _ = AlertStatus.objects.get_or_create(alert=alert, user=request.user)
            status.read = action!="restore"
            status.dismissed = action=="dismiss"
            status.snooze_until = today+timedelta(days=1) if action=="snooze" else None
            status.save()
        return Response(status=204)
    history = request.query_params.get("view")=="history"
    records = BusinessAlert.objects.filter(business=business)
    hidden = AlertStatus.objects.filter(user=request.user).filter(Q(dismissed=True)|Q(snooze_until__gt=today))
    if not history:
        records = records.filter(resolved_at__isnull=True).exclude(pk__in=hidden.values("alert_id"))
    if "before" in request.query_params:
        before = serializers.IntegerField(min_value=1).run_validation(request.query_params["before"])
        records = records.filter(pk__lt=before)
    page = list(records.order_by("-pk")[:51])
    statuses = {s.alert_id:s for s in AlertStatus.objects.filter(user=request.user, alert__in=page)}
    rows = []
    for alert in page[:50]:
        status = statuses.get(alert.pk)
        rows.append({"id":alert.pk, "category":alert.category, "message":alert.message, "created":alert.created_at,
                     "resolved":alert.resolved_at, "read":bool(status and status.read),
                     "dismissed":bool(status and status.dismissed),
                     "snooze_until":status.snooze_until if status and status.snooze_until and status.snooze_until>today else None})
    return Response({"rows":rows, "before":page[49].pk if len(page)>50 else None})
