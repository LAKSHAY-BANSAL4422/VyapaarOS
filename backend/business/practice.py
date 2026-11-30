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


@transaction.atomic
def create_evaluator_demo():
    """Seed a richly populated demo account (22 items, 4 employees) for evaluators."""
    User = get_user_model()
    owner, created = User.objects.get_or_create(username="evaluator", defaults={"is_active": True})
    if created or not owner.has_usable_password():
        owner.set_password("VyapaarDemo@2026")
        owner.is_active = True
        owner.save()
    owner = User.objects.select_for_update().get(pk=owner.pk)
    business, biz_created = Business.objects.get_or_create(
        owner=owner,
        practice_demo=False,
        public_demo=False,
        defaults={
            "name": "Bharat Kirana & Wholesale · Demo",
            "category": "Kirana & Wholesale",
            "state": "Delhi",
            "language": "English",
        },
    )
    if not biz_created and Product.objects.filter(business=business).count() >= 20:
        return business, False

    today = timezone.localdate()
    start = today - timedelta(weeks=10)
    BusinessSetup.objects.get_or_create(
        business=business,
        defaults={
            "owner_name": "Lakshay Bansal (Demo)",
            "constitution": "Sole proprietorship",
            "address": "42 Chandni Chowk, Delhi (Fictional Demo)",
            "currency": "INR",
            "gst_registered": True,
            "gstin": "07AABCU9603R1ZM",
            "fiscal_start_month": 4,
            "opening_cash": 45000,
            "opening_bank": 185000,
        },
    )

    catalogue = [
        ("TEA", "Assam Gold Tea", "Beverages", "box", 15, "8901001001", 85, 110, 5, 120, "T-01", 18),
        ("RICE", "Basmati Rice 5kg", "Groceries", "packet", 12, "8901001002", 340, 420, 5, 65, "R-01", 90),
        ("ATTA", "Chakki Fresh Atta 10kg", "Groceries", "bag", 10, "8901001003", 310, 380, 0, 50, "A-01", 60),
        ("SUGAR", "Refined Sugar 1kg", "Groceries", "kg", 25, "8901001004", 38, 46, 5, 140, None, None),
        ("DAL", "Toor Dal Premium 1kg", "Groceries", "kg", 20, "8901001005", 118, 148, 0, 80, None, None),
        ("OIL", "Mustard Oil 1L", "Groceries", "litre", 15, "8901001006", 132, 165, 5, 70, "O-01", 120),
        ("GHEE", "Desi Cow Ghee 500ml", "Dairy", "bottle", 10, "8901001007", 290, 360, 12, 35, "G-01", 25),
        ("MILK", "Toned Milk 1L Pack", "Dairy", "packet", 20, "8901001008", 52, 62, 0, 45, "M-01", 10),
        ("COFFEE", "Filter Coffee 200g", "Beverages", "packet", 10, "8901001009", 145, 190, 18, 30, None, None),
        ("BISCUIT", "Butter Biscuits Box", "Snacks", "box", 18, "8901001010", 24, 35, 18, 95, None, None),
        ("NAMKEEN", "Masala Bhujia 400g", "Snacks", "packet", 15, "8901001011", 72, 95, 12, 60, None, None),
        ("SOAP", "Herbal Bath Soap", "Personal Care", "piece", 25, "8901001012", 28, 38, 18, 110, None, None),
        ("SHAMPOO", "Ayurvedic Shampoo 200ml", "Personal Care", "bottle", 12, "8901001013", 110, 149, 18, 40, None, None),
        ("PASTE", "Mint Toothpaste 150g", "Personal Care", "piece", 20, "8901001014", 65, 88, 18, 55, None, None),
        ("DETG", "Washing Powder 1kg", "Home Care", "packet", 15, "8901001015", 82, 108, 18, 65, None, None),
        ("MASALA", "Garam Masala 100g", "Spices", "packet", 20, "8901001016", 54, 75, 5, 85, None, None),
        ("HALDI", "Turmeric Powder 200g", "Spices", "packet", 15, "8901001017", 48, 65, 5, 75, None, None),
        ("SALT", "Iodized Salt 1kg", "Groceries", "packet", 30, "8901001018", 18, 25, 0, 150, None, None),
        ("BOOK", "Ruled Register 200p", "Stationery", "piece", 15, "8901001019", 45, 65, 12, 50, None, None),
        ("PEN", "Blue Gel Pen Pack", "Stationery", "box", 12, "8901001020", 60, 85, 18, 45, None, None),
        ("HONEY", "Pure Forest Honey 500g", "Groceries", "bottle", 10, "8901001021", 210, 275, 5, 8, None, None),
        ("OLIVE", "Extra Virgin Olive Oil 500ml", "Groceries", "bottle", 5, "8901001022", 420, 540, 12, 14, None, None),
    ]

    prods = {}
    for sku, name, cat, unit, reorder, barcode, cost, sell, gst, qty, bcode, exp_days in catalogue:
        p, _ = Product.objects.get_or_create(
            business=business,
            sku=sku,
            defaults={"name": name, "category": cat, "unit": unit, "reorder_level": reorder, "barcode": barcode},
        )
        prods[sku] = (p, cost, sell, gst, qty, bcode, exp_days)

    def get_contact(name, kind, address, phone=""):
        c, _ = Contact.objects.get_or_create(
            business=business, name=name, kind=kind, defaults={"address": address, "phone": phone}
        )
        return c

    rahul = get_contact("Rahul", "customer", "18 Karol Bagh, Delhi", "9811001122")
    canteen = get_contact("Sunrise Canteen", "customer", "21 Connaught Place, Delhi", "9811002233")
    meera_tr = get_contact("Meera Traders", "customer", "9 Rohini Sector 7, Delhi", "9811003344")
    sharma_k = get_contact("Sharma Kirana", "customer", "55 Lajpat Nagar, Delhi", "9811004455")

    peepal = get_contact("Peepal Wholesale", "supplier", "8 Azadpur Yard, Delhi", "9810005500")
    hindustan = get_contact("Hindustan Distributors", "supplier", "12 Okhla Phase 2, Delhi", "9810006600")
    paper = get_contact("Paper Street Supply", "supplier", "2 Faridabad Industrial, Haryana", "9810007700")

    def add(kind, day, **fields):
        form = Operation(data={"kind": kind, "date": day, "request_id": uuid4(), **fields})
        form.is_valid(raise_exception=True)
        return record(business, owner, form.validated_data)

    # Initial stock purchase
    purchase_lines = []
    for sku, (p, cost, _sell, gst, qty, bcode, exp_days) in prods.items():
        ln = {"product": p.pk, "quantity": qty, "unit_price": cost, "gst_rate": gst}
        if bcode:
            ln["batch_code"] = bcode
            ln["expiry"] = today + timedelta(days=exp_days)
        purchase_lines.append(ln)

    bought = add("purchase", start, contact=peepal.pk, settlement="credit", due_date=start + timedelta(days=30),
                 tax_treatment="intrastate", lines=purchase_lines[:12])
    add("purchase", start, contact=hindustan.pk, settlement="bank", tax_treatment="intrastate", lines=purchase_lines[12:])
    add("payment", start + timedelta(days=2), reference=bought.pk, amount=15000, settlement="bank")

    # 10 weeks of sales, credit sales, receipts, and expenses
    for week in range(10):
        day = start + timedelta(days=7 * week + 2)
        add("sale", day, contact=canteen.pk, settlement="cash", tax_treatment="intrastate", lines=[
            {"product": prods["TEA"][0].pk, "quantity": 4 + (week % 3), "unit_price": 110, "gst_rate": 5, "batch_code": "T-01"},
            {"product": prods["RICE"][0].pk, "quantity": 2 + (week % 2), "unit_price": 420, "gst_rate": 5, "batch_code": "R-01"},
            {"product": prods["BISCUIT"][0].pk, "quantity": 5, "unit_price": 35, "gst_rate": 18},
        ])
        cr = add("sale", day, contact=rahul.pk if week % 2 == 0 else meera_tr.pk, settlement="credit",
                 due_date=day + timedelta(days=7), tax_treatment="intrastate", lines=[
                     {"product": prods["ATTA"][0].pk, "quantity": 2, "unit_price": 380, "gst_rate": 0, "batch_code": "A-01"},
                     {"product": prods["OIL"][0].pk, "quantity": 3, "unit_price": 165, "gst_rate": 5, "batch_code": "O-01"},
                 ])
        add("expense", day, amount=350 + week * 25, memo="Shop electricity & delivery", settlement="cash")
        if week % 3 != 0:
            add("receipt", day + timedelta(days=1), reference=cr.pk, amount=cr.total, settlement="bank")

    # Recent sales and open dues
    add("sale", today, contact=sharma_k.pk, settlement="upi", tax_treatment="intrastate", lines=[
        {"product": prods["SOAP"][0].pk, "quantity": 10, "unit_price": 38, "gst_rate": 18},
        {"product": prods["SUGAR"][0].pk, "quantity": 8, "unit_price": 46, "gst_rate": 5},
    ])
    inv = add("sale", today, contact=rahul.pk, settlement="credit", due_date=today + timedelta(days=7),
              tax_treatment="intrastate", lines=[{"product": prods["GHEE"][0].pk, "quantity": 4, "unit_price": 360, "gst_rate": 12, "batch_code": "G-01"}],
              memo="Festival ghee order")
    add("receipt", today, reference=inv.pk, amount=500, settlement="bank")
    add("expense", today, amount=450, memo="Courier & packaging", settlement="bank")

    PurchaseOrder.objects.create(business=business, supplier=paper, product=prods["BOOK"][0], quantity=40, unit_price=45)
    PurchaseOrder.objects.create(business=business, supplier=peepal, product=prods["HONEY"][0], quantity=25, unit_price=210)

    # 4 Employees with attendance & payroll
    emp_specs = [
        ("Aarav Sharma", "EMP01", 18000),
        ("Priya Verma", "EMP02", 15500),
        ("Ravi Kumar", "EMP03", 14000),
        ("Sneha Patel", "EMP04", 16500),
    ]
    emps = []
    for name, code, pay in emp_specs:
        e, _ = Employee.objects.get_or_create(business=business, code=code, defaults={"name": name, "basic_pay": pay})
        emps.append(e)

    month = today.replace(day=1)
    last_month = (month - timedelta(days=1)).replace(day=1)
    for days_ago in range(5):
        day = today - timedelta(days=days_ago)
        for idx, emp in enumerate(emps):
            Attendance.objects.get_or_create(
                employee=emp, date=day, defaults={"status": "leave" if (idx == 2 and days_ago == 1) else "present"}
            )
    post_payroll(business, owner, {
        "employee": emps[0].pk, "period": last_month, "allowance": 1000, "bonus": 500,
        "overtime_hours": 3, "overtime_rate": 150, "deduction": 200, "settlement": "bank",
    })
    Reminder.objects.get_or_create(business=business, description="Collect pending udhaar from Rahul & Meera Traders", due=today)
    refresh_alerts(business.pk)
    return business, True
