import csv
import io
from decimal import Decimal
from uuid import uuid4
from django.db import transaction
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .commerce import FINANCE, ZERO, access, money, open_books, post, require
from .commerce_models import Contact, Entry, OpeningImport, Product, StockLine


def rows(text):
    return list(csv.DictReader(io.StringIO(text.lstrip("\ufeff")))) if text else []


@never_cache
@api_view(["GET","POST"])
@transaction.atomic
def opening(request,pk):
    business,role=access(request,pk,lock=request.method=="POST")
    require(role,FINANCE)
    setup=getattr(business,"setup",None)
    if setup is None:
        raise serializers.ValidationError("Complete business setup first.")
    inventory=rows(setup.inventory)
    customers,suppliers=rows(setup.customers),rows(setup.suppliers)
    imported=OpeningImport.objects.filter(business=business).exists()
    if request.method=="GET":
        return Response({"imported":imported,"inventory":inventory,"customers":len(customers),"suppliers":len(suppliers),
                         "contacts_version":contact_version(setup)})
    if imported:
        return Response(status=204)
    if not (inventory or customers or suppliers):
        raise serializers.ValidationError("Add starting records in business setup first.")
    if inventory and Entry.objects.filter(business=business).exists():
        raise serializers.ValidationError("Opening stock must be imported before the first transaction.")
    costs=serializers.ListField(child=serializers.DecimalField(max_digits=12,decimal_places=2,min_value=ZERO),
                                max_length=1000).run_validation(request.data.get("unit_costs"))
    if len(costs)!=len(inventory):
        raise serializers.ValidationError("Provide the unit cost for each opening stock row.")
    # The source may have been edited in another session after the import review.
    source=request.data.get("inventory")
    if source!=inventory or request.data.get("contacts_version")!=contact_version(setup):
        raise serializers.ValidationError("Opening records changed. Reload and review the current import.")
    for kind,records in [("customer",customers),("supplier",suppliers)]:
        for r in records:
            name=serializers.CharField(max_length=140).run_validation(r["name"])
            phone=serializers.CharField(max_length=32,allow_blank=True).run_validation(r["phone"])
            if not Contact.objects.filter(business=business,kind=kind,name=name,phone=phone).exists():
                Contact.objects.create(business=business,kind=kind,name=name,phone=phone)
    if inventory:
        day=timezone.localdate()
        open_books(business,request.user,setup,day)
        entry=Entry.objects.create(business=business,actor=request.user,request_id=uuid4(),fingerprint="opening-stock",
            kind="opening stock",currency=setup.currency,date=day,business_name=business.name,total=0)
        total=ZERO
        for r,cost in zip(inventory,costs):
            name=serializers.CharField(max_length=140).run_validation(r["name"])
            qty=serializers.DecimalField(max_digits=15,decimal_places=3,min_value=ZERO).run_validation(r["quantity"])
            value=money(qty*cost)
            if value>=10**16 or total+value>=10**16:
                raise serializers.ValidationError("Opening stock value exceeds the supported range.")
            product=Product.objects.create(business=business,sku="OPEN-"+uuid4().hex[:12].upper(),name=name,
                                           quantity=qty,stock_value=value)
            StockLine.objects.create(entry=entry,product=product,name=name,quantity=qty,unit_price=cost,subtotal=value,stock_cost=value)
            total+=value
        entry.total=total
        entry.save(update_fields=["total"])
        post(entry,{"inventory":total,"opening equity":-total})
    OpeningImport.objects.create(business=business,actor=request.user)
    return Response(status=204)


def contact_version(setup):
    import hashlib
    return hashlib.sha256((setup.customers+"\0"+setup.suppliers).encode()).hexdigest()
