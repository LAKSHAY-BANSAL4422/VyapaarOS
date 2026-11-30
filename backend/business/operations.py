from decimal import Decimal
from uuid import uuid4

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .commerce import FINANCE, ZERO, Operation, access, money, open_books, post, record, require
from .commerce_models import Attendance, Contact, Employee, Entry, Payslip, Product, PurchaseOrder, Reminder, SalaryRate


class StaffForm(serializers.ModelSerializer):
    basic_pay = serializers.DecimalField(max_digits=14,decimal_places=2,min_value=ZERO)

    class Meta:
        model = Employee
        fields = ["id","code","name","basic_pay"]


class PayForm(serializers.Serializer):
    bonus = serializers.DecimalField(max_digits=12,decimal_places=2,min_value=ZERO,default=ZERO)
    overtime_hours = serializers.DecimalField(max_digits=6,decimal_places=2,min_value=ZERO,max_value=744,default=ZERO)
    overtime_rate = serializers.DecimalField(max_digits=10,decimal_places=2,min_value=ZERO,default=ZERO)
    employee = serializers.IntegerField(min_value=1)
    period = serializers.DateField()
    allowance = serializers.DecimalField(max_digits=12,decimal_places=2,min_value=ZERO,default=ZERO)
    deduction = serializers.DecimalField(max_digits=12,decimal_places=2,min_value=ZERO,default=ZERO)
    settlement = serializers.ChoiceField(choices=["cash","bank"])


def post_payroll(business, user, fields):
    form=PayForm(data=fields)
    form.is_valid(raise_exception=True)
    data=form.validated_data
    person=get_object_or_404(Employee,business=business,pk=data["employee"])
    period=data["period"].replace(day=1)
    setup=getattr(business,"setup",None)
    if not setup or period>timezone.localdate():
        raise serializers.ValidationError("Complete setup and choose a current or previous pay month.")
    if Payslip.objects.filter(employee=person,period=period).exists():
        raise serializers.ValidationError("This pay period has already been posted.")
    rate=person.salary_rates.filter(effective_month__lte=period).order_by("-effective_month").first()
    basic=rate.basic_pay if rate else person.basic_pay
    if bool(data["overtime_hours"])!=bool(data["overtime_rate"]):
        raise serializers.ValidationError("Supply both overtime hours and the hourly rate.")
    overtime=money(data["overtime_hours"]*data["overtime_rate"])
    gross=basic+data["allowance"]+data["bonus"]+overtime
    net=gross-data["deduction"]
    if net<0 or gross<=0:
        raise serializers.ValidationError("Deductions cannot exceed earnings, and earnings must be positive.")
    open_books(business,user,setup,timezone.localdate())
    entry=Entry.objects.create(business=business,actor=user,kind="payroll",request_id=uuid4(),fingerprint="payroll",
                               currency=setup.currency,date=timezone.localdate(),business_name=business.name,
                               memo=f"{person.name} · {period:%Y-%m}",settlement_method=data["settlement"],total=net)
    post(entry,{"expenses":gross,"payroll deductions":-data["deduction"],data["settlement"]:-net})
    return Payslip.objects.create(employee=person,period=period,gross=gross,deductions=data["deduction"],entry=entry,
                           employee_name=person.name,employee_code=person.code,basic_pay=basic,allowance=data["allowance"],
                           bonus=data["bonus"],overtime_hours=data["overtime_hours"],overtime_rate=data["overtime_rate"],overtime_pay=overtime)


class OrderForm(serializers.Serializer):
    supplier = serializers.IntegerField(min_value=1)
    product = serializers.IntegerField(min_value=1)
    quantity = serializers.DecimalField(max_digits=12,decimal_places=3,min_value=Decimal(".001"))
    unit_price = serializers.DecimalField(max_digits=12,decimal_places=2,min_value=Decimal(".01"))


@never_cache
@api_view(["GET","POST"])
@transaction.atomic
def operations(request,pk):
    business,role = access(request,pk,lock=request.method=="POST")
    require(role,FINANCE)
    if request.method=="GET":
        staff=Employee.objects.filter(business=business).order_by("name")
        month_start=timezone.localdate().replace(day=1)
        month_att=Attendance.objects.filter(employee__in=staff,date__gte=month_start).values("employee_id","employee__name","status")
        leave_map={s.pk:{"employee__name":s.name,"present":0,"absent":0,"leave":0} for s in staff}
        for row in month_att:
            bucket=leave_map.get(row["employee_id"])
            if bucket and row["status"] in ("present","absent","leave"):
                bucket[row["status"]]+=1
        return Response({"staff":StaffForm(staff,many=True).data,
                         "rates":list(SalaryRate.objects.filter(employee__in=staff).order_by("-effective_month","employee__name")
                                      .values("id","employee__name","effective_month","basic_pay")[:200]),
                         "reminders":list(Reminder.objects.filter(business=business,completed=False).order_by("due").values("id","description","due")),
                         "attendance":list(Attendance.objects.filter(employee__in=staff).order_by("-date").values("employee__name","date","status")[:100]),
                         "leave_summary":list(leave_map.values()),
                         "pay":list(Payslip.objects.filter(employee__in=staff).order_by("-period").values("employee__name","period","entry_id","entry__total")[:100]),
                         "orders":list(PurchaseOrder.objects.filter(business=business).order_by("-id").values("id","supplier__name","product__name","quantity","received_id")[:200])})
    action=request.data.get("action")
    if action=="staff":
        form=StaffForm(data=request.data)
        form.is_valid(raise_exception=True)
        if Employee.objects.filter(business=business,code=form.validated_data["code"]).exists():
            raise serializers.ValidationError("Employee code already exists.")
        form.save(business=business)
    elif action=="salary":
        person=get_object_or_404(Employee,business=business,
                pk=serializers.IntegerField(min_value=1).run_validation(request.data.get("employee")))
        period=serializers.DateField().run_validation(request.data.get("period")).replace(day=1)
        basic=serializers.DecimalField(max_digits=14,decimal_places=2,min_value=ZERO).run_validation(request.data.get("basic_pay"))
        if Payslip.objects.filter(employee=person,period__gte=period).exists():
            raise serializers.ValidationError("Choose an effective month after this employee's last posted payroll.")
        SalaryRate.objects.update_or_create(employee=person,effective_month=period,defaults={"basic_pay":basic})
    elif action=="attendance":
        identifier=serializers.IntegerField().run_validation(request.data.get("employee"))
        person=get_object_or_404(Employee,business=business,pk=identifier)
        day=serializers.DateField().run_validation(request.data.get("date"))
        if day>timezone.localdate():
            raise serializers.ValidationError("Attendance date is in the future.")
        status=serializers.ChoiceField(choices=["present","absent","leave"]).run_validation(request.data.get("status"))
        Attendance.objects.update_or_create(employee=person,date=day,defaults={"status":status})
    elif action=="pay":
        post_payroll(business,request.user,request.data)
    elif action=="remind":
        description=serializers.CharField(max_length=200).run_validation(request.data.get("description"))
        due=serializers.DateField().run_validation(request.data.get("due"))
        Reminder.objects.create(business=business,description=description,due=due)
    elif action=="complete":
        identifier=serializers.IntegerField().run_validation(request.data.get("reminder"))
        reminder=get_object_or_404(Reminder,business=business,pk=identifier)
        reminder.completed=True
        reminder.save(update_fields=["completed"])
    elif action=="order":
        form=OrderForm(data=request.data)
        form.is_valid(raise_exception=True)
        data=form.validated_data
        supplier=get_object_or_404(Contact,business=business,kind="supplier",pk=data["supplier"])
        product=get_object_or_404(Product,business=business,pk=data["product"])
        PurchaseOrder.objects.create(business=business,supplier=supplier,product=product,quantity=data["quantity"],unit_price=data["unit_price"])
    elif action=="receive":
        identifier=serializers.IntegerField().run_validation(request.data.get("order"))
        order=get_object_or_404(PurchaseOrder,business=business,pk=identifier)
        if not order.received_id:
            form=Operation(data={"kind":"purchase","request_id":str(uuid4()),"settlement":"credit","contact":order.supplier_id,
                                 "memo":f"Received purchase order #{order.pk}",
                                 "lines":[{"product":order.product_id,"quantity":order.quantity,"unit_price":order.unit_price,
                                           **{k:request.data[k] for k in ("batch_code","expiry") if request.data.get(k)}}]})
            form.is_valid(raise_exception=True)
            order.received=record(business,request.user,form.validated_data)
            order.save(update_fields=["received"])
    else:
        raise serializers.ValidationError("Unknown operation.")
    return Response(status=204)
