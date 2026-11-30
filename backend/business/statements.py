import csv
from decimal import Decimal

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .commerce import FINANCE, TRADING, access, require
from .commerce_models import Contact, Posting


@never_cache
@api_view(["GET"])
def statement(request,pk,contact_id):
    business,role=access(request,pk)
    party=get_object_or_404(Contact,business=business,pk=contact_id)
    require(role,TRADING if party.kind=="customer" else FINANCE)
    customer=party.kind=="customer"
    postings=Posting.objects.filter(entry__business=business,entry__contact=party,account="receivables" if customer else "payables").order_by("entry__date","entry_id")
    running=Decimal("0.00")
    rows=[]
    for p in postings.select_related("entry"):
        change=p.amount if customer else -p.amount
        running+=change
        rows.append({"date":p.entry.date,"record":p.entry_id,"kind":p.entry.kind,"change":str(change),"balance":str(running)})
    if request.query_params.get("export")=="csv":
        response=HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"]=f'attachment; filename="credit-statement-{party.pk}.csv"'
        writer=csv.writer(response)
        writer.writerow(["Date","Record","Type","Change","Outstanding balance"])
        for row in rows:
            writer.writerow(row.values())
        return response
    return Response({"name":party.name,"balance":str(running),"rows":rows})
