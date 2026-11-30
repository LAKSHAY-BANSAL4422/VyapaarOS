"""FY 2025-26, resident sole proprietor, ordinary income only, INR (new regime)."""
from decimal import Decimal
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response
from .commerce import FINANCE, ZERO, access, money, require

SOURCE="https://www.incometax.gov.in/iec/foportal/help/individual-business-profession"
VERSION="IN-AY2026-27-115BAC-v1"


def calculate(income):
    slabs=[]
    low=0
    for high,percent in [(400000,0),(800000,5),(1200000,10),(1600000,15),(2000000,20),(2400000,25),(5000000,30)]:
        taxable=max(ZERO,min(income,Decimal(high))-low)
        if taxable:
            slabs.append({"from":low,"through":high,"rate":percent,"income":str(taxable),"tax":str(money(taxable*percent/100))})
        low=high
    gross=sum((Decimal(r["tax"]) for r in slabs),ZERO)
    rebate=min(gross,Decimal(60000)) if income<=1200000 else ZERO
    marginal=max(ZERO,gross-(income-1200000)) if income>1200000 else ZERO
    base=gross-rebate-marginal
    cess=money(base*Decimal(".04"))
    return {"slabs":slabs,"tax":str(money(gross)),"rebate":str(money(rebate)),"marginal":str(money(marginal)),
            "cess":str(cess),"estimate":str(money(base+cess)),"source":SOURCE,"version":VERSION}


@never_cache
@api_view(["POST"])
def verify(request,pk):
    business,role=access(request,pk)
    require(role,FINANCE)
    setup=getattr(business,"setup",None)
    if not setup or setup.constitution!="Sole proprietorship" or setup.currency!="INR":
        raise serializers.ValidationError("This rule set supports INR sole proprietorships only.")
    if request.data.get("ordinary_resident") is not True or request.data.get("period")!="2025-26":
        raise serializers.ValidationError("Confirm the supported period, residency, regime and income type.")
    income=serializers.DecimalField(max_digits=9,decimal_places=0,min_value=ZERO,max_value=5000000).run_validation(request.data.get("income"))
    if income%10:
        raise serializers.ValidationError("Enter total taxable income rounded to the nearest ten rupees.")
    reported=serializers.DecimalField(max_digits=14,decimal_places=2,min_value=ZERO).run_validation(request.data.get("reported"))
    result=calculate(income)
    return Response({**result,"income":str(income),"reported":str(reported),
                     "difference":str(money(reported-Decimal(result["estimate"])))})
