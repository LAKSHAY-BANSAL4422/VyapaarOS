from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Max, Q, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .commerce_models import Contact, Entry, Membership, Posting, Product, StockBatch, StockLine
from .batches import move_stock, transaction_batch
from .models import Business

CENT = Decimal("0.01")
ZERO = Decimal("0")
KINDS = ["purchase", "sale", "receipt", "payment", "expense"]
FINANCE = {"owner", "manager", "accountant"}
TRADING = FINANCE | {"cashier"}
STOCK = FINANCE | {"stock"}


def accessible(user):
    return Business.objects.filter(Q(owner=user) | Q(membership__user=user), public_demo=False).distinct()


def access(request, pk, lock=False):
    # Separate access filtering from the row lock (PostgreSQL disallows DISTINCT FOR UPDATE).
    query = Business.objects.filter(pk__in=accessible(request.user).values("pk"))
    if lock:
        query = query.select_for_update()
    business = get_object_or_404(query, pk=pk)
    role = "owner" if business.owner_id == request.user.pk else Membership.objects.get(business=business, user=request.user).role
    return business, role


def require(role, allowed):
    if role not in allowed:
        raise PermissionDenied("Your business role does not allow this action.")


def money(amount):
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


class ProductForm(serializers.ModelSerializer):
    reorder_level = serializers.DecimalField(max_digits=15, decimal_places=3, min_value=ZERO, default=ZERO)

    class Meta:
        model = Product
        fields = ["id","name","sku","category","barcode","unit","reorder_level","quantity","stock_value"]
        read_only_fields = ["quantity","stock_value"]


class ContactForm(serializers.ModelSerializer):
    gstin = serializers.RegexField(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$", required=False, allow_blank=True)
    class Meta:
        model = Contact
        fields = ["id","kind","name","phone","address","gstin"]


class ItemForm(serializers.Serializer):
    batch_code = serializers.CharField(max_length=64, required=False, allow_blank=True)
    expiry = serializers.DateField(required=False)
    discount = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=ZERO, required=False)
    product = serializers.IntegerField(min_value=1)
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal(".001"))
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=CENT)
    gst_rate = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=ZERO, max_value=Decimal("100"), default=ZERO)
    inclusive = serializers.BooleanField(default=False)


class Operation(serializers.Serializer):
    request_id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=KINDS)
    date = serializers.DateField(default=timezone.localdate)
    due_date = serializers.DateField(required=False)
    contact = serializers.IntegerField(min_value=1, required=False)
    new_customer = serializers.CharField(max_length=140, required=False, allow_blank=True)
    reference = serializers.IntegerField(min_value=1, required=False)
    memo = serializers.CharField(max_length=250, allow_blank=True, default="")
    settlement = serializers.ChoiceField(choices=["cash","bank","upi","credit"], default="cash")
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=CENT, required=False)
    lines = ItemForm(many=True, required=False, max_length=100)
    tax_treatment = serializers.ChoiceField(choices=["none","interstate","intrastate","ut"], default="none")


def post(entry, legs):
    if sum(legs.values()) != 0:
        raise RuntimeError("Unbalanced journal")
    Posting.objects.bulk_create([Posting(entry=entry,account=account,amount=value)
                                for account,value in legs.items() if value])


def open_books(business, actor, setup, date):
    if Entry.objects.filter(business=business).exists():
        return
    opening = Entry.objects.create(business=business, actor=actor, request_id=uuid4(), fingerprint="opening",
                                   kind="opening", date=date, business_name=business.name, currency=setup.currency,
                                   total=setup.opening_cash+setup.opening_bank)
    post(opening, {"cash":setup.opening_cash, "bank":setup.opening_bank,
                   "opening equity":-setup.opening_cash-setup.opening_bank})


def stock_lines(business, entry, data):
    rows = data.get("lines", [])
    if not rows or len({(r["product"],r.get("batch_code","")) for r in rows}) != len(rows):
        raise ValidationError("Add at least one product and combine lines with the same product and batch.")
    total = cost = ZERO
    taxes = defaultdict(Decimal)
    purchasing = entry.kind == "purchase"
    for row in rows:
        product = get_object_or_404(Product, business=business, pk=row["product"])
        qty = row["quantity"]
        if not purchasing and qty > product.quantity:
            raise ValidationError(f"Insufficient stock for {product.name}.")
        discount = row.get("discount", ZERO)
        subtotal = money(qty * row["unit_price"]) - discount
        if subtotal <= 0:
            raise ValidationError("The discounted line amount must be positive.")
        rate = row["gst_rate"]
        if rate and entry.tax_treatment == "none":
            raise ValidationError("Select the transaction's GST treatment before entering a rate.")
        if row["inclusive"] and rate:
            gross = subtotal
            subtotal = money(gross / (1 + rate / 100))
            tax = gross - subtotal
        else:
            tax = money(subtotal * rate / 100)
        if tax:
            if entry.tax_treatment == "interstate":
                taxes["IGST"] += tax
            else:
                central = money(tax / 2)
                taxes["CGST"] += central
                taxes["UTGST" if entry.tax_treatment == "ut" else "SGST"] += tax - central
        if not CENT <= subtotal < 10**16:
            raise ValidationError("Line amount is outside the supported range.")
        value = subtotal if purchasing else money(product.stock_value * qty / product.quantity)
        batch = transaction_batch(product,row,purchasing,entry.date)
        move_stock(product,batch,qty if purchasing else -qty,value if purchasing else -value)
        StockLine.objects.create(entry=entry, product=product, batch=batch, name=product.name, quantity=qty,
                                 unit_price=row["unit_price"], subtotal=subtotal, stock_cost=value,
                                 gst_rate=rate,gst_amount=tax,inclusive=row["inclusive"],discount=discount)
        total += subtotal
        cost += value
    return total, cost, taxes


def record(business, user, data):
    setup = getattr(business, "setup", None)
    if not setup:
        raise ValidationError("Complete business setup before recording transactions.")
    fingerprint = sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()
    existing = Entry.objects.filter(business=business,request_id=data["request_id"]).first()
    if existing:
        if existing.fingerprint != fingerprint:
            raise ValidationError("This request ID belongs to another transaction.")
        return existing
    kind, settlement, date = data["kind"], data["settlement"], data["date"]
    if settlement=="upi":
        settlement="bank"
    if date > timezone.localdate() or Entry.objects.filter(business=business,date__gt=date).exists():
        raise ValidationError("Post in date order, using today or an earlier date.")
    if data.get("due_date",date) < date:
        raise ValidationError("Due date precedes transaction date.")
    open_books(business, user, setup, date)
    if data["tax_treatment"] != "none" and (not setup.gst_registered or setup.currency!="INR" or kind not in ["purchase","sale"]):
        raise ValidationError("Domestic GST recording requires a GST-registered INR business and a sale or purchase.")
    party = None
    if "contact" in data:
        party = get_object_or_404(Contact,business=business,pk=data["contact"])
    elif kind == "sale" and settlement == "credit" and data.get("new_customer", "").strip():
        cust_name = data["new_customer"].strip()
        party = Contact.objects.filter(business=business, kind="customer", name__iexact=cust_name).first()
        if party is None:
            party = Contact.objects.create(business=business, kind="customer", name=cust_name)
    entry = Entry(business=business, actor=user, kind=kind, currency=setup.currency, date=date,
                  due_date=data.get("due_date"), request_id=data["request_id"], fingerprint=fingerprint,
                  business_name=business.name, memo=data["memo"], tax_treatment=data["tax_treatment"],settlement_method=data["settlement"],total=0)
    if kind in ["sale","purchase"]:
        if (settlement=="credit" and not party) or (party and party.kind != ("customer" if kind=="sale" else "supplier")):
            raise ValidationError("Choose a matching customer or supplier for this transaction.")
        entry.contact = party
        entry.contact_name = party.name if party else ""
        if kind=="sale":
            year = date.year - int(date.month < setup.fiscal_start_month)
            # The caller holds the business row lock until all journals and stock lines are committed.
            previous = Entry.objects.filter(business=business,invoice_year=year).aggregate(last=Max("invoice_sequence"))["last"]
            entry.invoice_year = year
            entry.invoice_sequence = (previous or 0) + 1
            entry.invoice_number = f"INV/{year}/{entry.invoice_sequence:06d}"
            entry.seller_address = setup.address
            entry.seller_gstin = setup.gstin if setup.gst_registered else ""
            entry.buyer_address = party.address if party else ""
            entry.buyer_gstin = party.gstin if party else ""
        else:
            entry.buyer_address = setup.address
            entry.buyer_gstin = setup.gstin if setup.gst_registered else ""
            entry.seller_address = party.address if party else ""
            entry.seller_gstin = party.gstin if party else ""
        entry.save()
        if not data.get("lines") and kind == "sale" and settlement == "credit" and data.get("amount"):
            if data["tax_treatment"] != "none":
                raise ValidationError("Select a product line when charging GST on a credit sale.")
            amount = data["amount"]
            legs = {"sales": -amount, "receivables": amount}
        else:
            subtotal, cost, taxes = stock_lines(business, entry, data)
            amount = subtotal + sum(taxes.values())
            if kind=="purchase":
                legs = {"inventory":subtotal, ("payables" if settlement=="credit" else settlement):-amount}
                legs.update({"input "+name:value for name,value in taxes.items()})
            else:
                legs = {"sales":-subtotal, ("receivables" if settlement=="credit" else settlement):amount,
                        "cost of sales":cost,"inventory":-cost}
                legs.update({"output "+name:-value for name,value in taxes.items()})
    else:
        amount = data.get("amount")
        if settlement=="credit" or not amount:
            raise ValidationError("Enter an amount and choose cash or bank.")
        if kind=="expense":
            if not entry.memo:
                raise ValidationError("Describe the expense.")
            legs = {"expenses":amount,settlement:-amount}
        else:
            collecting = kind=="receipt"
            account = "receivables" if collecting else "payables"
            original = get_object_or_404(Entry,business=business,pk=data.get("reference"),kind="sale" if collecting else "purchase")
            due = Posting.objects.filter(Q(entry=original)|Q(entry__reference=original),account=account).aggregate(v=Sum("amount"))["v"] or ZERO
            if amount > abs(due):
                raise ValidationError("Amount exceeds the outstanding balance.")
            entry.reference = original
            entry.contact = original.contact
            entry.contact_name = original.contact_name
            signed = amount if collecting else -amount
            legs = {settlement:signed,account:-signed}
    if amount >= 10**16:
        raise ValidationError("Total exceeds the supported range.")
    entry.total = amount
    entry.save()
    post(entry, legs)
    return entry


@api_view(["POST"])
@transaction.atomic
def transact(request, pk):
    business, role = access(request, pk, lock=True)
    if "expected_actor" in request.data and request.data["expected_actor"] != request.user.username:
        raise PermissionDenied("Sign in with the account that created this expense.")
    form = Operation(data=request.data)
    form.is_valid(raise_exception=True)
    kind = form.validated_data["kind"]
    require(role, TRADING if kind in ["sale","receipt"] else FINANCE)
    entry = record(business,request.user,form.validated_data)
    if request.query_params.get("preview") == "1":
        result={"total":str(entry.total),"currency":entry.currency,"kind":entry.kind,"contact":entry.contact_name,
                "memo":entry.memo,"date":entry.date,"lines":[{"name":line.name,"qty":str(line.quantity),
                "price":str(line.unit_price),"batch":line.batch.code if line.batch_id else "",
                "discount":str(line.discount),"tax":str(line.gst_amount)} for line in entry.lines.select_related("batch")]}
        transaction.set_rollback(True)
        return Response(result)
    return Response({"id":entry.pk,"total":str(entry.total)})


@api_view(["POST"])
@transaction.atomic
def catalogue(request, pk, resource):
    business, role = access(request,pk,lock=True)
    if resource=="products":
        require(role, STOCK)
        form = ProductForm(data=request.data)
    elif resource=="contacts":
        require(role, TRADING)
        form = ContactForm(data=request.data)
    else:
        raise ValidationError("Unknown resource")
    form.is_valid(raise_exception=True)
    if resource=="products":
        sku = form.validated_data["sku"].upper()
        if Product.objects.filter(business=business,sku=sku).exists():
            raise ValidationError("SKU already exists in this business.")
        check_barcode(business, form.validated_data)
        form.save(business=business,sku=sku)
    else:
        form.save(business=business)
    return Response(form.data,status=201)


def check_barcode(business, data, product=None):
    barcode = data.get("barcode")
    if barcode and Product.objects.filter(business=business, barcode=barcode).exclude(pk=getattr(product,"pk",None)).exists():
        raise ValidationError({"barcode":"This barcode is already assigned to another product."})


@api_view(["PATCH"])
@transaction.atomic
def update_product(request, pk, product_id):
    business, role = access(request, pk, lock=True)
    require(role, STOCK)
    product = get_object_or_404(Product, business=business, pk=product_id)
    fields = {"name", "category", "barcode", "reorder_level"}
    if set(request.data) - fields:
        raise ValidationError("Only product name, category, barcode and reorder level can be edited.")
    form = ProductForm(product, data=request.data, partial=True)
    form.is_valid(raise_exception=True)
    check_barcode(business, form.validated_data, product)
    form.save()
    return Response(form.data)


@api_view(["PATCH"])
@transaction.atomic
def update_contact(request, pk, contact_id):
    business, role = access(request, pk, lock=True)
    contact = get_object_or_404(Contact, business=business, pk=contact_id)
    require(role, TRADING if contact.kind == "customer" else FINANCE)
    if set(request.data) - {"name", "phone", "address", "gstin"}:
        raise ValidationError("Only the contact name, phone, billing address and GSTIN can be edited.")
    form = ContactForm(contact, data=request.data, partial=True)
    form.is_valid(raise_exception=True)
    form.save()
    return Response(form.data)


@never_cache
@api_view(["GET"])
def stock_history(request, pk, product_id):
    business, _ = access(request, pk)
    product = get_object_or_404(Product, business=business, pk=product_id)
    lines = StockLine.objects.filter(product=product, entry__business=business)
    before = serializers.IntegerField(min_value=1).run_validation(request.query_params["before"]) if "before" in request.query_params else None
    # Reversals have their own posting date and record number, but reuse the original line.
    movements = []
    for reversed_entry, relation in [(False,"entry"), (True,"entry__reversal")]:
        events = lines.filter(**{relation+"__isnull":False})
        if before is not None:
            events = events.filter(**{relation+"__pk__lt":before})
        for number, day, kind, qty in events.order_by("-"+relation+"__pk").values_list(
                relation+"__pk", relation+"__date", "entry__kind").annotate(qty=Sum("quantity"))[:51]:
            delta = -qty if kind in ["sale","purchase return"] else qty
            movements.append({"record":number, "date":day, "kind":kind+" reversal" if reversed_entry else kind,
                              "change":str(-delta if reversed_entry else delta)})
    movements.sort(key=lambda item:item["record"], reverse=True)
    return Response({"rows":movements[:50], "before":movements[49]["record"] if len(movements)>50 else None})


@never_cache
@api_view(["GET"])
def books(request,pk):
    business,role = access(request,pk)
    setup = getattr(business,"setup",None)
    products = ProductForm(Product.objects.filter(business=business).order_by("name"),many=True).data
    batches = defaultdict(list)
    for batch in StockBatch.objects.filter(product__business=business,quantity__gt=0).order_by("expiry","code"):
        batches[batch.product_id].append({"code":batch.code, "expiry":batch.expiry, "quantity":str(batch.quantity)})
    for product in products:
        product["batches"] = batches[product["id"]]
    if role not in FINANCE:
        for product in products:
            product.pop("stock_value",None)
    result = {"id":pk,"name":business.name,"language":business.language,"role":role,"username":request.user.username,"currency":getattr(setup,"currency",None),
              "products":products,"contacts":[],"entries":[],"balances":{}}
    if role not in TRADING:
        return Response(result)
    result["contacts"] = ContactForm(Contact.objects.filter(business=business).order_by("name"),many=True).data
    entries = Entry.objects.filter(business=business)
    if role=="cashier":
        entries = entries.filter(kind__in=["sale","sale return","receipt"])
    rows = list(entries.order_by("-id").values("id","invoice_number","kind","date","total","contact_name","memo","due_date")[:200])
    invoice_ids = [r["id"] for r in rows if r["kind"] in ["sale","purchase"]]
    outstanding = defaultdict(Decimal)
    for r in Posting.objects.filter(Q(entry_id__in=invoice_ids)|Q(entry__reference_id__in=invoice_ids),
                                     account__in=["receivables","payables"]).values("entry_id","entry__reference_id").annotate(v=Sum("amount")):
        outstanding[r["entry__reference_id"] or r["entry_id"]] += r["v"]
    for row in rows:
        row["total"] = str(row["total"])
        row["outstanding"] = str(abs(outstanding[row["id"]]))
    result["entries"] = rows
    if role in FINANCE:
        result["balances"] = {row["account"]:str(row["v"]) for row in Posting.objects.filter(entry__business=business)
                              .values("account").annotate(v=Sum("amount"))}
        if setup and not rows:
            result["balances"].update(cash=str(setup.opening_cash),bank=str(setup.opening_bank),
                                      **{"opening equity":str(-setup.opening_cash-setup.opening_bank)})
    return Response(result)


@never_cache
@api_view(["GET"])
def document(request,pk,entry_id):
    business,role = access(request,pk)
    entry = get_object_or_404(Entry,business=business,pk=entry_id)
    require(role, TRADING if entry.kind in ["sale","sale return","receipt"] else FINANCE)
    lines = list(entry.lines.values("id","name","quantity","unit_price","subtotal","discount","gst_rate","gst_amount","batch__code","batch__expiry")
                 .annotate(returned=Sum("returns__quantity",filter=Q(returns__entry__reversal__isnull=True))).order_by("id"))
    for line in lines:
        line["available"] = str(line["quantity"] - (line.pop("returned") or ZERO))
        for field in ["quantity","unit_price","subtotal","discount","gst_rate","gst_amount"]:
            line[field] = str(line[field])
    tax_parts = {p.account.split(" ",1)[1]:str(abs(p.amount)) for p in entry.postings.all()
                 if p.account.startswith(("output ","input "))}
    settlement_parts = {}
    if entry.kind in ["sale return","purchase return"]:
        settlement_parts = {p.account:str(abs(p.amount)) for p in entry.postings.all()
                            if p.account in ["cash","bank","receivables","payables"]}
    notes = list(Entry.objects.filter(reference=entry,kind__in=["sale return","purchase return"]).order_by("pk")
                 .values("id","date","total","reversal__id")) if entry.kind in ["sale","purchase"] else []
    payslip = None
    if entry.kind=="payroll" and hasattr(entry,"payslip"):
        slip = entry.payslip
        payslip = {"period":slip.period.strftime("%Y-%m"), "employee":slip.employee_name or entry.memo.rsplit(" · ",1)[0],
                   "code":slip.employee_code,"gross":str(slip.gross),"deductions":str(slip.deductions),"earnings":None}
        if slip.basic_pay is not None:
            payslip["earnings"] = {field:str(getattr(slip,field)) for field in
                                   ["basic_pay","allowance","bonus","overtime_hours","overtime_rate","overtime_pay"]}
    payload = {"id":entry.pk,"kind":entry.kind,"currency":entry.currency,"date":entry.date,"total":str(entry.total),
               "number":entry.invoice_number,"seller_address":entry.seller_address,"seller_gstin":entry.seller_gstin,
               "buyer_address":entry.buyer_address,"buyer_gstin":entry.buyer_gstin,"due_date":entry.due_date,
               "settlement":entry.settlement_method,"tax_parts":tax_parts,"settlement_parts":settlement_parts,"returns":notes,"payslip":payslip,
               "business":entry.business_name,"contact":entry.contact_name,"memo":entry.memo,"lines":lines,
               "reference":entry.reference_id, "can_return":role in FINANCE and entry.kind in ["sale","purchase"]
               and not hasattr(entry,"reversal") and any(Decimal(row["available"])>0 for row in lines)}
    if request.query_params.get("format_type") == "pdf":
        from django.http import HttpResponse
        from .pdf import build_document_pdf
        safe_num = (entry.invoice_number or f"document-{entry.pk}").replace("/", "-")
        response = HttpResponse(build_document_pdf(payload, entry.pk), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{safe_num}.pdf"'
        return response
    return Response(payload)


@never_cache
@api_view(["GET"])
def outstanding_documents(request, pk):
    business, role = access(request, pk)
    kind = serializers.ChoiceField(choices=["receipt", "payment"]).run_validation(request.query_params.get("kind"))
    collecting = kind == "receipt"
    require(role, TRADING if collecting else FINANCE)
    postings = Posting.objects.filter(entry__business=business, account="receivables" if collecting else "payables")
    postings = postings.annotate(document_id=Coalesce("entry__reference_id", "entry_id"))
    documents = Entry.objects.filter(business=business, kind="sale" if collecting else "purchase")
    query = request.query_params.get("q", "").strip()[:140]
    if query:
        condition = Q(contact_name__icontains=query) | Q(invoice_number__icontains=query)
        number = query.removeprefix("#")
        if number.isascii() and number.isdecimal() and len(number)<=18:
            condition |= Q(pk=int(number))
        postings = postings.filter(document_id__in=documents.filter(condition).values("pk"))
    if "before" in request.query_params:
        before = serializers.IntegerField(min_value=1).run_validation(request.query_params["before"])
        postings = postings.filter(document_id__lt=before)
    amounts = postings.values("document_id").annotate(balance=Sum("amount")).exclude(balance=0).order_by("-document_id")
    page = list(amounts[:51])
    originals = documents.in_bulk([row["document_id"] for row in page[:50]])
    return Response({"rows":[{"id":row["document_id"],"name":originals[row["document_id"]].contact_name,
                              "number":originals[row["document_id"]].invoice_number,
                              "due":str(abs(row["balance"]))} for row in page[:50] if row["document_id"] in originals],
                     "before":page[49]["document_id"] if len(page)>50 else None})


@never_cache
@api_view(["GET","POST","DELETE"])
@transaction.atomic
def members(request,pk):
    business,role = access(request,pk,lock=True)
    require(role,{"owner"})
    if request.method=="GET":
        return Response(list(Membership.objects.filter(business=business).values("user__username","role")))
    username = serializers.CharField(max_length=150).run_validation(request.data.get("username"))
    user = get_object_or_404(get_user_model(),username=username,is_active=True)
    if user.pk==business.owner_id:
        raise ValidationError("The owner's access is managed separately.")
    if request.method=="DELETE":
        Membership.objects.filter(user=user,business=business).delete()
    else:
        role = serializers.ChoiceField(choices=Membership.Role.choices).run_validation(request.data.get("role"))
        Membership.objects.update_or_create(user=user,business=business,defaults={"role":role})
    return Response(status=204)


@api_view(["POST"])
@transaction.atomic
def reverse(request,pk,entry_id):
    business,role=access(request,pk,lock=True)
    require(role,FINANCE)
    original=get_object_or_404(Entry,business=business,pk=entry_id)
    existing=Entry.objects.filter(reversal_of=original).first()
    if existing:
        return Response({"id":existing.pk})
    if original.kind not in KINDS+["sale return","purchase return"]:
        raise ValidationError("This entry requires a separate adjustment.")
    if hasattr(original,"purchaseorder"):
        raise ValidationError("A received purchase order requires a supplier return.")
    if original.kind in ["purchase","sale","purchase return","sale return"]:
        if Entry.objects.filter(reference=original,reversal_of__isnull=True,reversal__isnull=True).exists():
            raise ValidationError("Reverse linked payments and returns first.")
        ids=original.lines.values_list("product_id",flat=True)
        if StockLine.objects.filter(product_id__in=ids,entry_id__gt=original.pk,entry__reversal__isnull=True).exists():
            raise ValidationError("Reverse later stock movements for these products first.")
        for line in original.lines.select_related("batch"):
            sign=1 if original.kind in ["sale","purchase return"] else -1
            move_stock(Product.objects.get(pk=line.product_id),line.batch,sign*line.quantity,sign*line.stock_cost)
    reason=serializers.CharField(max_length=250).run_validation(request.data.get("reason"))
    entry=Entry.objects.create(business=business,actor=request.user,request_id=uuid4(),fingerprint="reversal",
            kind="reversal",currency=original.currency,date=timezone.localdate(),business_name=business.name,
            contact=original.contact,contact_name=original.contact_name,reference=original.reference or original,
            reversal_of=original,memo=reason,total=-original.total)
    post(entry,{leg.account:-leg.amount for leg in original.postings.all()})
    return Response({"id":entry.pk})
