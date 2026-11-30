import csv
from decimal import Decimal

from django.db.models import Q
from django.http import HttpResponse


def register_csv(ledger, side):
    kind = "sale" if side=="outward" else "purchase"
    kinds = [kind,kind+" return"]
    documents = ledger.filter(Q(kind__in=kinds)|Q(kind="reversal",reversal_of__kind__in=kinds)).select_related(
        "reversal_of","reference","reversal_of__reference").prefetch_related("postings").order_by("date","id")
    tax_sign = -1 if side=="outward" else 1
    prefix = "output " if side=="outward" else "input "
    taxes = ["CGST","SGST","UTGST","IGST"]

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="gst-{side}-register.csv"'
    writer = csv.writer(response)
    writer.writerow(["Posting date","Record ID","Type","Original document","Counterparty","Counterparty GSTIN",
                     "Supply treatment","Net before GST",*taxes,"Document total","Currency"])
    for entry in documents.iterator(chunk_size=250):
        source = entry.reversal_of or entry
        original = source.reference if source.kind.endswith(" return") else source
        parts = {p.account[len(prefix):]:tax_sign*p.amount for p in entry.postings.all() if p.account.startswith(prefix)}
        gross = source.total if entry.reversal_of_id is None else -source.total
        net = gross-sum(parts.values())
        party = source.contact_name
        if party.lstrip().startswith(("=","+","-","@")) or party.startswith(("\t","\r","\n")):
            party = "'"+party
        writer.writerow([entry.date,entry.pk,entry.kind,original.invoice_number or f"#{original.pk}",party,
                         source.buyer_gstin if side=="outward" else source.seller_gstin,source.tax_treatment,
                         net,*[format(parts.get(tax,Decimal(0)),".2f") for tax in taxes],gross,source.currency])
    return response
