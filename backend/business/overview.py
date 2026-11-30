from datetime import timedelta

from django.db.models import Count, F, Q, Sum
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .commerce import FINANCE, ZERO, access, money
from .commerce_models import Entry, Posting, Product, StockBatch


def weekly_figures(business, today):
    start = today - timedelta(days=27)
    weeks = [{} for _ in range(4)]
    rows = Posting.objects.filter(entry__business=business, entry__date__range=(start, today),
                                  account__in=["sales", "cost of sales", "expenses"]).values(
        "entry__date", "account").annotate(net=Sum("amount"))
    for row in rows:
        week = weeks[(row["entry__date"] - start).days // 7]
        account = row["account"]
        week[account] = week.get(account, ZERO) + row["net"]
    result = []
    for index, week in enumerate(weeks):
        first = start + timedelta(weeks=index)
        sales = -week.get("sales", ZERO)
        gross = sales - week.get("cost of sales", ZERO)
        expenses = week.get("expenses", ZERO)
        values = dict(sales=sales, gross_profit=gross, expenses=expenses, net_profit=gross-expenses)
        result.append({"start":first, "end":first+timedelta(days=6),
                       **{key:format(money(value or ZERO), "f") for key,value in values.items()}})
    return result


def compute_health_score(sales, net_profit, cash, bank, receivables, payables, low_stock, total_products):
    # Deterministic 0-100 composite business health score
    if sales > ZERO:
        margin = float(net_profit / sales)
        profit_pts = max(0, min(30, round(margin * 100))) if net_profit > ZERO else 5
    else:
        profit_pts = 15

    liquid = cash + bank
    if liquid > ZERO and payables <= ZERO:
        liquidity_pts = 30
    elif payables > ZERO:
        ratio = float(liquid / payables) if liquid > ZERO else 0.0
        liquidity_pts = max(4, min(30, round(ratio * 25)))
    else:
        liquidity_pts = 12

    if sales <= ZERO or receivables <= ZERO:
        receivables_pts = 20
    else:
        dso_ratio = float(receivables / sales)
        receivables_pts = max(4, min(20, round(20 * (1.2 - min(1.0, dso_ratio)))))

    if total_products <= 0 or low_stock <= 0:
        stock_pts = 20
    else:
        stock_pts = max(0, round(20 * (1 - min(1.0, low_stock / total_products))))

    score = max(0, min(100, profit_pts + liquidity_pts + receivables_pts + stock_pts))
    grade = "Excellent" if score >= 80 else "Good" if score >= 60 else "Fair" if score >= 40 else "Needs attention"
    return {
        "score": score,
        "grade": grade,
        "factors": {
            "profitability": profit_pts,
            "liquidity": liquidity_pts,
            "receivables": receivables_pts,
            "inventory": stock_pts,
        },
    }


@never_cache
@api_view(["GET"])
def overview(request, pk):
    business, role = access(request, pk)
    today = timezone.localdate()
    month_start = today.replace(day=1)
    setup = getattr(business, "setup", None)
    stock = Product.objects.filter(business=business).aggregate(
        products=Count("pk"), low_stock=Count("pk", filter=Q(quantity__lte=F("reorder_level"))))
    expiring_batches = [
        {
            "product": b.product.name,
            "code": b.code,
            "expiry": str(b.expiry),
            "quantity": str(b.quantity),
            "expired": b.expiry < today,
        }
        for b in StockBatch.objects.filter(
            product__business=business, quantity__gt=0, expiry__isnull=False, expiry__lte=today + timedelta(days=30),
        ).select_related("product").order_by("expiry")[:8]
    ]
    result = {**stock, "date": today, "month_start": month_start, "expiring_batches": expiring_batches,
              "currency": setup.currency if setup else None, "financial": None, "health_score": None}
    if role not in FINANCE or not setup:
        return Response(result)

    balances = {}
    monthly = {}
    accounts = Posting.objects.filter(entry__business=business, entry__date__lte=today).values("account").annotate(
        balance=Sum("amount"), period_balance=Sum("amount", filter=Q(entry__date__gte=month_start)))
    for row in accounts:
        balances[row["account"]] = row["balance"]
        monthly[row["account"]] = row["period_balance"] or ZERO
    if not Entry.objects.filter(business=business).exists():
        balances.update(cash=setup.opening_cash, bank=setup.opening_bank)
    sales = -monthly.get("sales", ZERO)
    gross = sales - monthly.get("cost of sales", ZERO)
    expenses = monthly.get("expenses", ZERO)
    net_profit = gross - expenses
    cash = balances.get("cash", ZERO)
    bank = balances.get("bank", ZERO)
    receivables = balances.get("receivables", ZERO)
    payables = -balances.get("payables", ZERO)
    figures = {"sales": sales, "gross_profit": gross, "expenses": expenses, "net_profit": net_profit,
               "cash": cash, "bank": bank,
               "customer_dues": receivables, "supplier_dues": payables,
               "inventory_value": balances.get("inventory", ZERO)}
    result["weeks"] = weekly_figures(business, today)
    result["financial"] = {k:format(money(v) if v else money(ZERO), "f") for k,v in figures.items()}
    result["health_score"] = compute_health_score(
        sales, net_profit, cash, bank, receivables, payables,
        stock.get("low_stock") or 0, stock.get("products") or 0,
    )
    return Response(result)
