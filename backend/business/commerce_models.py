from django.conf import settings
from django.db import models
from django.db.models import Q

from .models import Business


class Membership(models.Model):
    class Role(models.TextChoices):
        MANAGER = "manager", "Manager"
        ACCOUNTANT = "accountant", "Accountant"
        CASHIER = "cashier", "Cashier"
        STOCK = "stock", "Inventory staff"
        EMPLOYEE = "employee", "Employee"

    business = models.ForeignKey(Business, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=16, choices=Role.choices)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["business", "user"], name="unique_member")]


class Product(models.Model):
    business = models.ForeignKey(Business, on_delete=models.PROTECT)
    sku = models.CharField(max_length=60)
    category = models.CharField(max_length=80, blank=True)
    barcode = models.CharField(max_length=80, blank=True)
    name = models.CharField(max_length=140)
    unit = models.CharField(max_length=20, default="piece")
    reorder_level = models.DecimalField(max_digits=15, decimal_places=3, default=0)
    quantity = models.DecimalField(max_digits=15, decimal_places=3, default=0)
    stock_value = models.DecimalField(max_digits=18, decimal_places=2, default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["business","sku"], name="unique_business_sku"),
                       models.UniqueConstraint(fields=["business", "barcode"], condition=~Q(barcode=""), name="unique_business_barcode"),
                       models.CheckConstraint(condition=Q(quantity__gte=0, stock_value__gte=0), name="stock_nonnegative")]


class StockBatch(models.Model):
    product = models.ForeignKey(Product, related_name="batches", on_delete=models.PROTECT)
    code = models.CharField(max_length=64)
    expiry = models.DateField(null=True)
    quantity = models.DecimalField(max_digits=15, decimal_places=3, default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["product", "code"], name="unique_product_batch"),
                       models.CheckConstraint(condition=Q(quantity__gte=0), name="batch_quantity_nonnegative")]


class Contact(models.Model):
    business = models.ForeignKey(Business, on_delete=models.PROTECT)
    kind = models.CharField(max_length=12, choices=[("customer","Customer"),("supplier","Supplier")])
    name = models.CharField(max_length=140)
    phone = models.CharField(max_length=32, blank=True)
    address = models.CharField(max_length=500, blank=True)
    gstin = models.CharField(max_length=15, blank=True)


class Entry(models.Model):
    business = models.ForeignKey(Business, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    request_id = models.UUIDField()
    fingerprint = models.CharField(max_length=64)
    kind = models.CharField(max_length=16)
    currency = models.CharField(max_length=3)
    date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    contact = models.ForeignKey(Contact, null=True, on_delete=models.PROTECT)
    contact_name = models.CharField(max_length=140, blank=True)
    business_name = models.CharField(max_length=120)
    invoice_number = models.CharField(max_length=32, blank=True)
    invoice_year = models.PositiveSmallIntegerField(null=True)
    invoice_sequence = models.PositiveIntegerField(null=True)
    seller_address = models.CharField(max_length=500, blank=True)
    seller_gstin = models.CharField(max_length=15, blank=True)
    buyer_address = models.CharField(max_length=500, blank=True)
    buyer_gstin = models.CharField(max_length=15, blank=True)
    reference = models.ForeignKey("self", null=True, on_delete=models.PROTECT)
    reversal_of = models.OneToOneField("self", null=True, related_name="reversal", on_delete=models.PROTECT)
    memo = models.CharField(max_length=250, blank=True)
    total = models.DecimalField(max_digits=18, decimal_places=2)
    due_date = models.DateField(null=True)
    tax_treatment = models.CharField(max_length=12, default="none")
    tax_version = models.CharField(max_length=16, default="domestic-v1")
    settlement_method = models.CharField(max_length=10,blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["business","request_id"], name="unique_operation_key"),
                       models.UniqueConstraint(fields=["business","invoice_year","invoice_sequence"], name="unique_annual_invoice"),
                       models.UniqueConstraint(fields=["business","invoice_number"], condition=~Q(invoice_number=""), name="unique_issued_invoice")]
        indexes = [models.Index(fields=["business","date"])]


class Posting(models.Model):
    entry = models.ForeignKey(Entry, related_name="postings", on_delete=models.PROTECT)
    account = models.CharField(max_length=30)
    amount = models.DecimalField(max_digits=18, decimal_places=2)  # positive debit, negative credit


class StockLine(models.Model):
    batch = models.ForeignKey(StockBatch, null=True, on_delete=models.PROTECT)
    original_line = models.ForeignKey("self", null=True, related_name="returns", on_delete=models.PROTECT)
    returned_before = models.DecimalField(max_digits=15, decimal_places=3, default=0)
    entry = models.ForeignKey(Entry, related_name="lines", on_delete=models.PROTECT)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    name = models.CharField(max_length=140)
    quantity = models.DecimalField(max_digits=15, decimal_places=3)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    subtotal = models.DecimalField(max_digits=18, decimal_places=2)
    discount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    stock_cost = models.DecimalField(max_digits=18, decimal_places=2)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    gst_amount = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    inclusive = models.BooleanField(default=False)


class Employee(models.Model):
    business = models.ForeignKey(Business,on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=32)
    basic_pay = models.DecimalField(max_digits=14,decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["business","code"],name="unique_employee_code")]


class Attendance(models.Model):
    employee = models.ForeignKey(Employee,on_delete=models.PROTECT)
    date = models.DateField()
    status = models.CharField(max_length=12)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["employee","date"],name="one_attendance_day")]


class SalaryRate(models.Model):
    employee = models.ForeignKey(Employee, related_name="salary_rates", on_delete=models.PROTECT)
    effective_month = models.DateField()
    basic_pay = models.DecimalField(max_digits=14,decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["employee","effective_month"],name="one_salary_rate_per_month")]


class Payslip(models.Model):
    employee_name = models.CharField(max_length=120, blank=True)
    employee_code = models.CharField(max_length=32, blank=True)
    basic_pay = models.DecimalField(max_digits=14, decimal_places=2, null=True)
    allowance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    bonus = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    overtime_hours = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    overtime_rate = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    overtime_pay = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    employee = models.ForeignKey(Employee,on_delete=models.PROTECT)
    period = models.DateField()
    gross = models.DecimalField(max_digits=16,decimal_places=2)
    deductions = models.DecimalField(max_digits=16,decimal_places=2)
    entry = models.OneToOneField(Entry,on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["employee","period"],name="once_per_pay_period")]


class PurchaseOrder(models.Model):
    business = models.ForeignKey(Business,on_delete=models.PROTECT)
    supplier = models.ForeignKey(Contact,on_delete=models.PROTECT)
    product = models.ForeignKey(Product,on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=12,decimal_places=3)
    unit_price = models.DecimalField(max_digits=12,decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    received = models.OneToOneField(Entry,null=True,on_delete=models.PROTECT)


class ReviewedDocument(models.Model):
    business = models.ForeignKey(Business,on_delete=models.PROTECT)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    title = models.CharField(max_length=160)
    category = models.CharField(max_length=24)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


class Reminder(models.Model):
    business = models.ForeignKey(Business,on_delete=models.PROTECT)
    description = models.CharField(max_length=200)
    due = models.DateField()
    completed = models.BooleanField(default=False)


class BusinessAlert(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE)
    source = models.CharField(max_length=64)
    category = models.CharField(max_length=20)
    message = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["business","source"], condition=Q(resolved_at__isnull=True),
                                               name="unique_active_business_alert")]


class AlertStatus(models.Model):
    alert = models.ForeignKey(BusinessAlert, on_delete=models.CASCADE, related_name="user_status")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    read = models.BooleanField(default=False)
    dismissed = models.BooleanField(default=False)
    snooze_until = models.DateField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["alert","user"], name="unique_alert_user_status")]


class SandboxPaymentLink(models.Model):
    import uuid
    invoice = models.OneToOneField(Entry,on_delete=models.PROTECT)
    reference = models.UUIDField(default=uuid.uuid4,unique=True)
    amount_paise = models.BigIntegerField()
    provider_id = models.CharField(max_length=80,blank=True)
    url = models.URLField(blank=True)
    verified_paid = models.BooleanField(default=False)


class OpeningImport(models.Model):
    business = models.OneToOneField(Business,on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class BankRow(models.Model):
    business = models.ForeignKey(Business,on_delete=models.PROTECT)
    bank_reference = models.CharField(max_length=120)
    date = models.DateField()
    amount = models.DecimalField(max_digits=16,decimal_places=2)
    matched = models.OneToOneField(Posting,null=True,on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["business","bank_reference"],name="unique_statement_reference")]
