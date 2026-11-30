"""Fictional, writable books for an existing workspace owner."""
from datetime import timedelta
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .alerts import refresh_alerts
from .commerce import Operation, record
from .commerce_models import Attendance, BankRow, Contact, Employee, Product, PurchaseOrder, Reminder, ReviewedDocument, SalaryRate
from .models import Business, BusinessSetup
from .operations import post_payroll


def seed_rice(business, owner):
    rice, created = Product.objects.get_or_create(business=business, sku="RICE", defaults={
        "name":"Rice", "category":"Groceries", "unit":"packet", "reorder_level":10})
    if created:
        operation = Operation(data={"kind":"purchase","date":timezone.localdate(),"request_id":uuid4(),
                                    "memo":"Fictional rice stock", "lines":[{"product":rice.pk,"quantity":50,"unit_price":"70"}]})
        operation.is_valid(raise_exception=True)
        record(business, owner, operation.validated_data)
    Contact.objects.get_or_create(business=business, kind="customer", name="Rahul",
                                  defaults={"address":"Sample Bazaar, Delhi"})


@transaction.atomic
def create_practice_business(owner):
    # Serialize concurrent seeds for the same owner and preserve subsequent practice edits.
    owner = get_user_model().objects.select_for_update().get(pk=owner.pk)
    business, created = Business.objects.get_or_create(owner=owner, practice_demo=True, defaults={
        "name":"Chandni Market Â· Demo", "category":"General store", "state":"Delhi", "language":"English"})
    if not created:
        seed_rice(business, owner)
        return business, False

    today = timezone.localdate()
    start = today-timedelta(weeks=10)
    BusinessSetup.objects.create(business=business, owner_name="Fictional demo owner", constitution="Sole proprietorship",
        address="14 Sample Market, Delhi (fictional)", currency="INR", gst_registered=True, gstin="07AAAAA0000A1Z5",
        fiscal_start_month=4, opening_cash=18000, opening_bank=68000)

    def product(sku, name, category, unit, reorder, barcode):
        return Product.objects.create(business=business, sku=sku, name=name, category=category,
                                      unit=unit, reorder_level=reorder, barcode=barcode)

    tea = product("TEA","Assam tea","Groceries","box",15,"00071001")
    book = product("BOOK","Ruled notebook","Stationery","book",18,"00071002")
    pen = product("PEN","Blue ballpoint pen","Stationery","piece",20,"00071003")
    folder = product("FILE","Document folder","Stationery","piece",10,"00071004")

    def contact(name, kind, address):
        return Contact.objects.create(business=business, name=name, kind=kind, address=address)

    canteen = contact("Sunrise Canteen","customer","21 Example Lane, Delhi")
    library = contact("Market Reading Room","customer","4 Sample Road, Delhi")
    supplier = contact("Peepal Wholesale","supplier","8 Sample Yard, Delhi")
    paper = contact("Paper Street Supply","supplier","2 Example Road, Haryana")

    def line(item, quantity, price, rate, **extra):
        return {"product":item.pk, "quantity":quantity, "unit_price":price, "gst_rate":rate, **extra}

    def add(kind, day, **fields):
        form = Operation(data={"kind":kind,"date":day,"request_id":uuid4(),**fields})
        form.is_valid(raise_exception=True)
        return record(business,owner,form.validated_data)

    bought = add("purchase",start,contact=supplier.pk,settlement="credit",due_date=start+timedelta(days=30),
        tax_treatment="intrastate",lines=[
            line(tea,130,62,5,batch_code="T-01",expiry=today+timedelta(days=12)),
            line(tea,40,64,5,batch_code="T-02",expiry=today+timedelta(days=120))])
    add("purchase",start,contact=paper.pk,settlement="bank",tax_treatment="interstate",
        lines=[line(book,100,30,12),line(pen,120,8,18),line(folder,6,24,18)])
    add("payment",start+timedelta(days=1),reference=bought.pk,amount=5000,settlement="bank")
    for week in range(10):
        day = start+timedelta(days=7*week+3)
        add("sale",day,contact=canteen.pk,settlement="cash",tax_treatment="intrastate",
            lines=[line(tea,4+week%4,95+week,5,batch_code="T-01"),line(pen,3+week%3,15,18)])
        sale = add("sale",day,contact=library.pk,settlement="credit",due_date=day+timedelta(days=7),
                   tax_treatment="intrastate",lines=[line(book,3+week%4,48,12)])
        if week%3:
            add("receipt",day,reference=sale.pk,amount=sale.total,settlement="bank")
        add("expense",day,amount=65+week*2,memo="Market delivery",settlement="cash")

    add("sale",today,contact=library.pk,settlement="upi",tax_treatment="intrastate",lines=[line(pen,4,15,18)])
    invoice = add("sale",today,contact=canteen.pk,settlement="credit",due_date=today+timedelta(days=7),
                  tax_treatment="intrastate",lines=[line(tea,5,100,5,batch_code="T-01")],memo="Canteen tea order")
    receipt = add("receipt",today,reference=invoice.pk,amount=200,settlement="bank")
    expense = add("expense",today,amount=225,memo="Shop courier service",settlement="bank")
    for entry,reference,matched in [(receipt,"DEMO-RECEIPT-200",False),(expense,"DEMO-COURIER-225",True)]:
        leg = entry.postings.get(account="bank")
        BankRow.objects.create(business=business,bank_reference=reference,date=today,amount=leg.amount,
                               matched=leg if matched else None)

    PurchaseOrder.objects.create(business=business,supplier=paper,product=folder,quantity=30,unit_price=24)
    employee = Employee.objects.create(business=business,name="Meera Shah",code="DM-01",basic_pay=14000)
    second = Employee.objects.create(business=business,name="Kabir Sen",code="DM-02",basic_pay=12000)
    month = today.replace(day=1)
    last_month = (month-timedelta(days=1)).replace(day=1)
    SalaryRate.objects.create(employee=employee,effective_month=last_month,basic_pay=14500)
    for days_ago in range(7):
        day = today-timedelta(days=days_ago)
        Attendance.objects.create(employee=employee,date=day,status="present")
        Attendance.objects.create(employee=second,date=day,status="leave" if days_ago==2 else "present")
    post_payroll(business,owner,{"employee":employee.pk,"period":last_month,"allowance":500,"bonus":300,
                                 "overtime_hours":2,"overtime_rate":125,"deduction":150,"settlement":"bank"})
    Reminder.objects.create(business=business,description="Confirm the folder delivery with Paper Street Supply",due=today)
    ReviewedDocument.objects.create(business=business,reviewer=owner,title="Fictional courier receipt",category="receipt",
                                    content="Sample receipt for shop courier service. Paid INR 225 by bank.")
    refresh_alerts(business.pk)
    seed_rice(business, owner)
    return business, True
