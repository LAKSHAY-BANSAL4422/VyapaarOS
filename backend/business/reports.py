import csv
from datetime import timedelta
from decimal import Decimal
from statistics import median

from django.db.models import Case, Count, F, Max, Q, Sum, When
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .commerce import FINANCE, ZERO, access, money, require
from .commerce_models import Entry, Posting, Product, PurchaseOrder, StockLine
from .returns import allocated
from .gst_register import register_csv


class Period(serializers.Serializer):
    start = serializers.DateField(required=False)
    end = serializers.DateField(required=False)
    reported_output = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    price_change = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=-100, max_value=100, default=ZERO)
    expense_change = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=-100, max_value=100, default=ZERO)

    def validate(self, data):
        today = timezone.localdate()
        data.setdefault("end",today)
        data.setdefault("start",data["end"].replace(day=1))
        if data["end"] < data["start"] or (data["end"]-data["start"]).days>730:
            raise serializers.ValidationError("Choose a period of up to two years with the end after the start.")
        return data


def weekly_cash_projection(business, end, balance):
    start = end - timedelta(days=27)
    cash = Posting.objects.filter(entry__business=business, entry__date__lte=end,
                                  account__in=["cash", "bank"]).exclude(entry__kind="opening")
    if not cash.filter(entry__date__lte=start).exists() or end > timezone.localdate():
        return None
    weeks = [ZERO] * 4
    daily = cash.filter(entry__date__gte=start).values("entry__date").annotate(net=Sum("amount"))
    for row in daily:
        weeks[(row["entry__date"] - start).days // 7] += row["net"]
    mean = money(sum(weeks) / 4)
    last_estimate = money(sum(weeks[:3]) / 3)
    return {"start":end+timedelta(days=1), "end":end+timedelta(days=7),
            "weekly_net":str(mean), "closing":str(money(balance + mean)),
            "last_estimate":str(last_estimate), "last_actual":str(money(weeks[3])),
            "last_error":str(money(abs(last_estimate-weeks[3])))}


def gst_audit_summary(business, start, end, ledger=None):
    if ledger is None:
        ledger = Entry.objects.filter(business=business, date__range=(start, end))
    posts = Posting.objects.filter(entry__in=ledger)
    accounts = {r["account"]: r["net"] for r in posts.values("account").annotate(net=Sum("amount"))}
    # Recalculate from original pricing inputs, independently of the stored tax postings.
    recalculated = ZERO
    for relation, sign in [("entry__in", 1), ("entry__reversal__in", -1)]:
        lines = StockLine.objects.filter(**{relation: ledger}, entry__kind__in=["sale", "sale return"]).select_related("original_line")
        for line in lines.iterator():
            source = line.original_line or line
            extended = money(source.quantity * source.unit_price) - source.discount
            rate = source.gst_rate
            tax = extended - money(extended * 100 / (100 + rate)) if source.inclusive else money(extended * rate / 100)
            if line.original_line_id:
                tax = -allocated(tax, line.returned_before, line.quantity, source.quantity)
            recalculated += sign * tax
    output = -sum((v for k, v in accounts.items() if k.startswith("output ")), ZERO)
    inputs = sum((v for k, v in accounts.items() if k.startswith("input ")), ZERO)
    return {"output": money(output), "input_recorded": money(inputs), "recalculated": money(recalculated),
            "posting_difference": money(output - recalculated)}


def stock_reorder_summary(business, end):
    window = end - timedelta(days=27)
    products = list(Product.objects.filter(business=business).order_by("name"))
    def net(field):
        return Sum(Case(When(entry__kind="sale return", then=-F(field)), default=F(field)))
    movement = {r["product_id"]: r for r in StockLine.objects.filter(
        Q(entry__reversal__isnull=True) | Q(entry__reversal__date__gt=end),
        entry__business=business, entry__kind__in=["sale", "sale return"], entry__date__range=(window, end))
        .values("product_id").annotate(qty=net("quantity"), revenue=net("subtotal"), cost=net("stock_cost"))}
    restock = []
    for p in products:
        sample = movement.get(p.pk)
        if not sample:
            continue
        weekly = max(ZERO, sample["qty"]) / 4
        restock.append({"name": p.name, "unit": p.unit, "weekly_units": str(weekly.quantize(Decimal(".001"))),
                        "suggested_units": str(max(ZERO, weekly + p.reorder_level - p.quantity).quantize(Decimal(".001"))),
                        "margin": str(sample["revenue"] - sample["cost"])})
    low_items = [{"name": p.name, "sku": p.sku, "unit": p.unit, "quantity": str(p.quantity),
                  "reorder_level": str(p.reorder_level)} for p in products if p.quantity <= p.reorder_level]
    return restock, low_items


def daily_briefing_summary(business, today=None):
    today = today or timezone.localdate()
    today_posts = Posting.objects.filter(entry__business=business, entry__date=today)
    day_sales = -(today_posts.filter(account="sales").aggregate(v=Sum("amount"))["v"] or ZERO)
    day_cash = today_posts.filter(account__in=["cash", "bank"]).exclude(entry__kind="opening").aggregate(v=Sum("amount"))["v"] or ZERO
    credit = Posting.objects.filter(entry__business=business, account__in=["receivables", "payables"])
    paid = {r["entry__reference_id"]: r["net"] for r in credit.filter(entry__reference__isnull=False)
            .values("entry__reference_id").annotate(net=Sum("amount"))}
    overdue_count = 0
    for item in credit.filter(entry__reference__isnull=True).values("entry_id", "entry__due_date", "amount"):
        remainder = abs(item["amount"] + paid.get(item["entry_id"], ZERO))
        due = item["entry__due_date"]
        if remainder and due and (today - due).days > 0:
            overdue_count += 1
    low_stock_count = Product.objects.filter(business=business, quantity__lte=F("reorder_level")).count()
    return {"today": today, "today_sales": money(day_sales), "today_cash_change": money(day_cash),
            "overdue_count": overdue_count, "low_stock_count": low_stock_count}


@never_cache
@api_view(["GET"])
def reports(request,pk):
    business,role = access(request,pk)
    require(role,FINANCE)
    period = Period(data=request.query_params)
    period.is_valid(raise_exception=True)
    args = period.validated_data
    start,end = args["start"],args["end"]
    ledger = Entry.objects.filter(business=business,date__range=(start,end))
    export = request.query_params.get("format_type")
    if export in ["gst-outward","gst-inward"]:
        return register_csv(ledger,export.removeprefix("gst-"))
    posts = Posting.objects.filter(entry__in=ledger)
    if request.query_params.get("format_type") == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="general-ledger.csv"'
        output = csv.writer(response)
        output.writerow(["Date","Record","Type","Account","Debit","Credit","Currency"])
        for row in posts.order_by("entry__date","entry_id","pk").values_list(
                "entry__date","entry_id","entry__kind","account","amount","entry__currency").iterator():
            output.writerow([*row[:4],max(ZERO,row[4]),max(ZERO,-row[4]),row[5]])
        return response
    accounts = {r["account"]:r["net"] for r in posts.values("account").annotate(net=Sum("amount"))}
    closing={r["account"]:r["net"] for r in Posting.objects.filter(entry__business=business,entry__date__lte=end)
             .values("account").annotate(net=Sum("amount"))}
    assets=sum((v for k,v in closing.items() if k in ["cash","bank","inventory","receivables"] or k.startswith("input ")),ZERO)
    liabilities=-sum((v for k,v in closing.items() if k in ["payables","payroll deductions"] or k.startswith("output ")),ZERO)
    retained=-sum((closing.get(k,ZERO) for k in ["sales","cost of sales","expenses"]),ZERO)
    equity=-closing.get("opening equity",ZERO)+retained
    months=posts.filter(account="sales").annotate(month=TruncMonth("entry__date")).values("month").annotate(net=Sum("amount")).order_by("month")
    cashrows=posts.filter(account__in=["cash","bank"]).exclude(entry__kind="opening")
    inflow=cashrows.filter(amount__gt=0).aggregate(v=Sum("amount"))["v"] or ZERO
    outflow=-(cashrows.filter(amount__lt=0).aggregate(v=Sum("amount"))["v"] or ZERO)
    sales = -accounts.get("sales",ZERO)
    cogs,expenses = accounts.get("cost of sales",ZERO),accounts.get("expenses",ZERO)
    gst_audit = gst_audit_summary(business, start, end, ledger)
    output, inputs, recalculated = gst_audit["output"], gst_audit["input_recorded"], gst_audit["recalculated"]
    valid_sales = Q(reversal__isnull=True) | Q(reversal__date__gt=end)
    sale_rows = list(ledger.filter(valid_sales, kind="sale").order_by("date","id").values("id","date","total"))
    amounts = [row["total"] for row in sale_rows]
    anomalies = []
    if len(amounts)>=8:
        middle = median(amounts)
        mad = median([abs(a-middle) for a in amounts])
        anomalies = [r["id"] for r in sale_rows if mad and abs(r["total"]-middle)>5*mad]
    # Only project when four complete weeks of recorded business history are available.
    window = end-timedelta(days=27)
    history = Entry.objects.filter(business=business,date__lte=end)
    forecast = None
    if end <= timezone.localdate() and history.filter(valid_sales, kind="sale",date__lte=window).exists():
        window_sales = Posting.objects.filter(entry__in=history,entry__date__gte=window,account="sales").aggregate(v=Sum("amount"))["v"] or ZERO
        forecast = str(money(-window_sales / 4))
    today=timezone.localdate()
    today_posts=Posting.objects.filter(entry__business=business,entry__date=today)
    day_sales=-(today_posts.filter(account="sales").aggregate(v=Sum("amount"))["v"] or ZERO)
    day_cash=today_posts.filter(account__in=["cash","bank"]).exclude(entry__kind="opening").aggregate(v=Sum("amount"))["v"] or ZERO
    credit=Posting.objects.filter(entry__business=business,account__in=["receivables","payables"])
    paid={r["entry__reference_id"]:r["net"] for r in credit.filter(entry__reference__isnull=False)
          .values("entry__reference_id").annotate(net=Sum("amount"))}
    aging={"Current":ZERO,"1–30 days":ZERO,"31–60 days":ZERO,"61–90 days":ZERO,"Over 90 days":ZERO}
    overdue=[]
    for item in credit.filter(entry__reference__isnull=True).values("entry_id","account","entry__due_date","entry__contact_name","amount"):
        remainder=abs(item["amount"]+paid.get(item["entry_id"],ZERO))
        due=item["entry__due_date"]
        days=(today-due).days if due else 0
        if item["account"]=="receivables":
            bucket="Current" if days<=0 else "1–30 days" if days<=30 else "31–60 days" if days<=60 else "61–90 days" if days<=90 else "Over 90 days"
            aging[bucket]+=remainder
        if remainder and days>0:
            overdue.append({"id":item["entry_id"],"party":item["entry__contact_name"],"days":days,"amount":str(remainder),"account":item["account"]})
    restock, low_items = stock_reorder_summary(business, end)
    restock_view = [{k: v for k, v in item.items() if k != "unit"} for item in restock]

    # Expanded Anomaly Detection
    detected_anomalies = []
    dup_groups = list(
        ledger.filter(total__gt=ZERO, reversal__isnull=True)
        .values("date", "kind", "total")
        .annotate(c=Count("id"))
        .filter(c__gt=1)
        .order_by("-date")[:5]
    )
    for d in dup_groups:
        detected_anomalies.append({
            "type": "duplicate",
            "severity": "warning",
            "title": f"Repeated {d['kind']} amount",
            "detail": f"{d['c']} {d['kind']} entries of {money(d['total'])} on {d['date']}.",
        })
    seq_rows = list(
        Entry.objects.filter(business=business, kind="sale", invoice_sequence__isnull=False)
        .values("invoice_year", "invoice_sequence")
        .order_by("invoice_year", "invoice_sequence")
    )
    by_year = {}
    for sr in seq_rows:
        by_year.setdefault(sr["invoice_year"], []).append(sr["invoice_sequence"])
    for yr, seqs in by_year.items():
        if seqs:
            missing = sorted(set(range(1, max(seqs) + 1)) - set(seqs))
            if missing:
                preview = ", ".join(str(x) for x in missing[:5])
                detected_anomalies.append({
                    "type": "sequence_gap",
                    "severity": "warning",
                    "title": f"Missing invoice sequence(s) in FY {yr}",
                    "detail": f"Gap(s) at sequence: {preview}" + ("…" if len(missing) > 5 else ""),
                })
    exp_months = list(
        posts.filter(account="expenses")
        .annotate(month=TruncMonth("entry__date"))
        .values("month")
        .annotate(net=Sum("amount"))
        .order_by("month")
    )
    if len(exp_months) >= 2:
        prior_avg = sum((r["net"] for r in exp_months[:-1]), ZERO) / (len(exp_months) - 1)
        latest_exp = exp_months[-1]["net"]
        if prior_avg > ZERO and latest_exp > prior_avg * Decimal("1.5"):
            detected_anomalies.append({
                "type": "expense_spike",
                "severity": "alert",
                "title": "Expense spike detected",
                "detail": f"{exp_months[-1]['month'].strftime('%Y-%m')} expenses ({money(latest_exp)}) exceeded prior average ({money(prior_avg)}) by >50%.",
            })
    if anomalies:
        detected_anomalies.append({
            "type": "sale_outlier",
            "severity": "info",
            "title": "Unusual sale amounts (5× MAD)",
            "detail": "Entry IDs: " + ", ".join(f"#{n}" for n in anomalies[:5]),
        })

    # Predictive Analytics (revenue, expenses & product demand)
    month_vals = [(-r["net"]) for r in months]
    if len(month_vals) >= 2:
        next_rev = max(ZERO, month_vals[-1] + (month_vals[-1] - month_vals[-2]) * Decimal("0.5"))
        trend_dir = "up" if month_vals[-1] > month_vals[-2] else "down" if month_vals[-1] < month_vals[-2] else "flat"
    elif month_vals:
        next_rev = max(ZERO, month_vals[-1])
        trend_dir = "flat"
    else:
        next_rev = money(Decimal(forecast) * 4) if forecast else ZERO
        trend_dir = "flat"
    exp_vals = [r["net"] for r in exp_months]
    next_exp = max(ZERO, sum(exp_vals, ZERO) / len(exp_vals)) if exp_vals else ZERO
    top_demand = [
        {"name": item["name"], "weekly_units": item["weekly_units"], "projected_30d": round(float(item["weekly_units"]) * 4.28, 1)}
        for item in sorted(restock, key=lambda x: -float(x["weekly_units"]))[:3]
        if float(item["weekly_units"]) > 0
    ]
    predictive = {
        "next_month_revenue": str(money(next_rev)),
        "next_month_expenses": str(money(next_exp)),
        "projected_net_profit": str(money(next_rev - next_exp)),
        "trend": trend_dir,
        "top_demand": top_demand,
    }

    # CRM insights: top customers by revenue & last purchase date
    crm_rows = (
        Entry.objects.filter(business=business, kind="sale", contact__isnull=False)
        .values("contact_id", "contact__name", "contact__phone")
        .annotate(revenue=Sum("total"), orders=Count("pk"), last_purchase=Max("date"))
        .order_by("-revenue")[:5]
    )
    crm_insights = [
        {
            "id": r["contact_id"],
            "name": r["contact__name"],
            "phone": r["contact__phone"] or "",
            "orders": r["orders"],
            "revenue": str(money(r["revenue"] or ZERO)),
            "last_purchase": str(r["last_purchase"]),
        }
        for r in crm_rows
    ]

    # Supplier performance: fill rate, total spend, average lead time
    po_rows = PurchaseOrder.objects.filter(business=business).select_related("supplier", "received")
    sup_map = {}
    for po in po_rows:
        entry = sup_map.setdefault(po.supplier_id, {
            "id": po.supplier_id, "name": po.supplier.name,
            "total_orders": 0, "received_orders": 0, "total_spend": ZERO, "lead_days": [],
        })
        entry["total_orders"] += 1
        entry["total_spend"] += money(po.quantity * po.unit_price)
        if po.received_id and po.received:
            entry["received_orders"] += 1
            entry["lead_days"].append(max(0, (po.received.date - po.created_at.date()).days))
    supplier_performance = [
        {
            "id": v["id"],
            "name": v["name"],
            "total_orders": v["total_orders"],
            "received_orders": v["received_orders"],
            "fill_rate": round(v["received_orders"] * 100 / v["total_orders"], 1) if v["total_orders"] else 0.0,
            "avg_lead_days": round(sum(v["lead_days"]) / len(v["lead_days"]), 1) if v["lead_days"] else None,
            "total_spend": str(money(v["total_spend"])),
        }
        for v in sorted(sup_map.values(), key=lambda x: -x["total_spend"])[:5]
    ]

    # Dead stock: products in stock with zero sales in the last 30 days
    active_product_ids = set(
        StockLine.objects.filter(
            entry__business=business, entry__kind="sale", entry__date__gte=today - timedelta(days=30),
        ).values_list("product_id", flat=True)
    )
    dead_stock = [
        {
            "id": p.pk,
            "name": p.name,
            "sku": p.sku,
            "quantity": str(p.quantity),
            "unit": p.unit,
            "stock_value": str(money(p.stock_value)),
        }
        for p in Product.objects.filter(business=business, quantity__gt=0)
        .exclude(pk__in=active_product_ids)
        .order_by("-stock_value")[:10]
    ]

    projected_sales = money(sales * (1 + args["price_change"]/100))
    projected_expenses = money(expenses * (1 + args["expense_change"]/100))
    scenario_profit = projected_sales - projected_expenses - cogs
    return Response({"start":start,"end":end,"sales":str(money(sales)),"cost":str(money(cogs)),
                     "scenario":{"profit":str(money(scenario_profit)), "change":str(money(scenario_profit-(sales-cogs-expenses))),
                                 "sales":str(projected_sales), "expenses":str(projected_expenses)},
                     "cash_forecast":weekly_cash_projection(business,end,closing.get("cash",ZERO)+closing.get("bank",ZERO)),
                     "assets":str(money(assets)),"liabilities":str(money(liabilities)),"equity":str(money(equity)),
                     "inflow":str(money(inflow)),"outflow":str(money(outflow)),
                     "months":[{"month":r["month"].strftime("%Y-%m"),"sales":str(-r["net"])} for r in months],
                     "expenses":str(money(expenses)),"gross_profit":str(money(sales-cogs)),
                     "profit":str(money(sales-cogs-expenses)),"output":str(money(output)),"input_recorded":str(money(inputs)),
                     "recalculated":str(money(recalculated)),"posting_difference":str(money(output-recalculated)),
                     "reported_difference":str(money(args["reported_output"]-recalculated)) if "reported_output" in args else None,
                     "sale_count":len(amounts),"unusual_sales":anomalies,"anomalies":detected_anomalies,
                     "predictive":predictive,"forecast":forecast,
                     "crm_insights":crm_insights,"supplier_performance":supplier_performance,"dead_stock":dead_stock,
                     "today":today,"today_sales":str(money(day_sales)),"today_cash_change":str(money(day_cash)),
                     "overdue":sorted(overdue,key=lambda item:-item["days"]),"aging":{k:str(money(v)) for k,v in aging.items()},
                     "stock_plan":restock_view,"low_stock":[p["name"] for p in low_items]})
