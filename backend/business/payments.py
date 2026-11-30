"""Razorpay test-mode links. Sandbox money is kept separate from the business ledger."""
import base64
import hashlib
import hmac
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

from django.db import transaction
from django.db.models import Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .commerce import FINANCE, access, require
from .commerce_models import Entry, Posting, SandboxPaymentLink


def configured():
    return bool(os.getenv("RAZORPAY_KEY_ID","").startswith("rzp_test_") and os.getenv("RAZORPAY_KEY_SECRET") and os.getenv("RAZORPAY_WEBHOOK_SECRET"))


def provider(method, suffix, data=None):
    auth=base64.b64encode((os.environ["RAZORPAY_KEY_ID"]+":"+os.environ["RAZORPAY_KEY_SECRET"]).encode()).decode()
    req=Request("https://api.razorpay.com/v1/payment_links"+suffix,method=method,
                headers={"Authorization":"Basic "+auth,"Content-Type":"application/json"},
                data=json.dumps(data).encode() if data else None)
    with urlopen(req,timeout=8) as res:
        return json.load(res)


@never_cache
@api_view(["GET","POST"])
def payments(request,pk):
    business,role=access(request,pk)
    require(role,FINANCE)
    links=SandboxPaymentLink.objects.filter(invoice__business=business)
    if request.method=="GET":
        return Response({"configured":configured(),"links":list(links.values("invoice_id","amount_paise","url","verified_paid"))})
    if not configured():
        return Response({"detail":"api key not set till now"},status=503)
    from rest_framework import serializers
    identifier=serializers.IntegerField(min_value=1).run_validation(request.data.get("invoice"))
    invoice=get_object_or_404(Entry,pk=identifier,business=business,kind="sale",currency="INR")
    due=Posting.objects.filter(Q(entry=invoice)|Q(entry__reference=invoice),account="receivables").aggregate(v=Sum("amount"))["v"]
    if not due or due<=0:return Response({"detail":"Choose an outstanding INR credit invoice."},status=400)
    link,_=SandboxPaymentLink.objects.get_or_create(invoice=invoice,defaults={"amount_paise":int(due*100)})
    if link.amount_paise!=int(due*100):
        return Response({"detail":"The outstanding balance changed since this test link was requested."},status=409)
    if not link.provider_id:
        ref=str(link.reference)
        try:
            matches=provider("GET","?reference_id="+ref).get("items",[])
            data=next((r for r in matches if r.get("reference_id")==ref),None)
            if data is None:
                data=provider("POST","",{"reference_id":ref,"amount":link.amount_paise,"currency":"INR",
                              "description":f"Sandbox invoice {invoice.pk}","notify":{"sms":False,"email":False}})
            if data.get("amount")!=link.amount_paise or data.get("currency")!="INR" or data.get("reference_id")!=ref:
                raise ValueError("Mismatched provider metadata")
            url=data["short_url"]
            if urlsplit(url).scheme!="https" or not urlsplit(url).hostname:
                raise ValueError("Invalid URL")
            link.provider_id=data["id"]
            link.url=url
            link.save(update_fields=["url","provider_id"])
        except (HTTPError,URLError,OSError,ValueError,KeyError):
            return Response({"detail":"Test provider unavailable or link creation pending. Retry to retrieve the same reference."},status=502)
    return Response({"url":link.url})


@csrf_exempt
@require_POST
@transaction.atomic
def webhook(request):
    if not configured():
        return JsonResponse({"detail":"Test integration disabled"},status=503)
    raw=request.body
    expected=hmac.new(os.environ["RAZORPAY_WEBHOOK_SECRET"].encode(),raw,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,request.headers.get("X-Razorpay-Signature","")):
        return JsonResponse({"detail":"Invalid signature"},status=403)
    try:
        data=json.loads(raw)
        if data["event"]!="payment_link.paid":
            return JsonResponse({"accepted":True})
        entity=data["payload"]["payment_link"]["entity"]
        link=SandboxPaymentLink.objects.select_for_update().filter(provider_id=entity["id"]).first()
        if link is None:
            return JsonResponse({"detail":"Unrecognised test link"},status=404)
        if (str(link.reference)!=entity.get("reference_id") or entity.get("status")!="paid" or
                entity.get("currency")!="INR" or entity.get("amount_paid")!=link.amount_paise):
            return JsonResponse({"detail":"Event does not match the recorded test link"},status=400)
        link.verified_paid=True
        link.save(update_fields=["verified_paid"])
    except (KeyError,TypeError,ValueError):
        return JsonResponse({"detail":"Invalid event"},status=400)
    return JsonResponse({"accepted":True})
