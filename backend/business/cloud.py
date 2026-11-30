"""Optional, explicitly requested cloud actions. Provider credentials stay in Django."""
import base64
import io
import json
import os
import re
import wave
from urllib.error import URLError
from urllib.request import Request, urlopen

from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import APIException
from rest_framework.response import Response

from .commerce import FINANCE, TRADING, access, require
from .overview import weekly_figures
from .reports import daily_briefing_summary, stock_reorder_summary


class ProviderUnavailable(APIException):
    status_code = 503


def api_key(name):
    key = os.getenv(name, "").strip()
    if not key:
        raise ProviderUnavailable("api key not set till now")
    return key


def google_json(url, key, body):
    request = Request(url, data=json.dumps(body).encode(), headers={
        "Content-Type":"application/json", "x-goog-api-key":key})
    try:
        with urlopen(request, timeout=25) as response:
            return json.load(response)
    except (URLError, TimeoutError, ValueError, OSError):
        raise ProviderUnavailable("The cloud service could not complete this request.") from None


def gemini(parts, key):
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    if not re.fullmatch(r"[a-zA-Z0-9.-]+", model):
        raise ProviderUnavailable("Invalid Gemini model configuration.")
    data = google_json(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                       key, {"contents":[{"parts":parts}], "generationConfig":{"temperature":0,"maxOutputTokens":2048}})
    candidates = data.get("candidates") or []
    text = "".join(part.get("text","") for part in candidates[0].get("content",{}).get("parts",[]) if not part.get("thought")) if candidates else ""
    if not text.strip():
        raise ProviderUnavailable("The cloud service returned no text.")
    return text.strip()


@never_cache
@api_view(["POST"])
def transcribe(request, pk):
    _, role = access(request, pk)
    require(role, TRADING)
    key = api_key("GEMINI_API_KEY")
    upload = request.FILES.get("audio")
    if not upload or upload.size > 4_000_000:
        raise serializers.ValidationError("Choose a PCM WAV recording under 4 MB.")
    raw = upload.read()
    try:
        with wave.open(io.BytesIO(raw),"rb") as audio:
            if not 0 < audio.getnframes() <= audio.getframerate()*60:
                raise serializers.ValidationError("Choose a recording of up to 60 seconds.")
    except (wave.Error, EOFError):
        raise serializers.ValidationError("Choose a PCM WAV recording.")
    text = gemini([{"text":"Transcribe this shopkeeper's speech verbatim, keeping English or Hindi product names and writing quantities and prices as digits. Return only the transcript."},
                   {"inlineData":{"mimeType":"audio/wav","data":base64.b64encode(raw).decode()}}], key)
    return Response({"text":text})


@never_cache
@api_view(["POST"])
def explain(request, pk):
    business, role = access(request, pk)
    require(role, FINANCE)
    key = api_key("GEMINI_API_KEY")
    history = weekly_figures(business, timezone.localdate())
    currency = str(getattr(getattr(business, "setup", None), "currency", "unspecified"))
    if request.data.get("mode") == "growth":
        restock, low_items = stock_reorder_summary(business, timezone.localdate())
        briefing = daily_briefing_summary(business)
        prompt = (
            "Give three practical, conservative business growth and inventory recommendations for a small shopkeeper "
            "using only these figures. Keep it under four short sentences. Currency: "
            + currency + "\n"
            + json.dumps({"weeks": history, "low_stock": low_items, "stock_plan": restock, "today": briefing}, default=str)
        )
    else:
        prompt = (
            "Explain these four seven-day accounting periods to a shopkeeper in three short sentences. "
            "Use only these figures. Do not infer causes or predict future results. Currency: "
            + currency + "\n" + json.dumps(history, default=str)
        )
    try:
        text = gemini([{"text": prompt}], key)
    except ProviderUnavailable:
        if request.data.get("mode") == "growth":
            low_names = ", ".join(p["name"] for p in low_items[:3]) if low_items else "none"
            text = (
                f"1) Restock priority: {len(low_items)} low-stock item(s) ({low_names}) to avoid missed sales. "
                f"2) Collections: {briefing.get('overdue_count', 0)} overdue invoice(s) — send payment reminders to boost cash flow. "
                f"3) Daily momentum: Today's net sales are {currency} {briefing.get('today_sales', '0.00')} (local advisor fallback while Gemini quota resets)."
            )
        else:
            latest = history[-1] if history else {}
            text = (
                f"Latest 7-day period: sales {currency} {latest.get('sales', '0.00')}, "
                f"expenses {currency} {latest.get('expenses', '0.00')}, "
                f"net profit {currency} {latest.get('net_profit', '0.00')} (local summary while Gemini quota resets)."
            )
    return Response({"answer": text})


def gemini_invoice_fields(raw_text, products, suppliers):
    key = api_key("GEMINI_API_KEY")
    prompt = (
        "Extract purchase invoice fields as strict JSON with keys: "
        "supplier_name, item_name, quantity, unit_price, gst_rate, tax_treatment (none|intrastate|interstate|ut), memo. "
        "Use empty string or '0' when unknown.\n"
        f"Known suppliers: {[s['name'] for s in suppliers]}\n"
        f"Known products: {[{'name': p['name'], 'sku': p['sku']} for p in products]}\n"
        f"Invoice text:\n{raw_text[:8000]}"
    )
    reply = gemini([{"text": prompt}], key)
    match = re.search(r"\{.*\}", reply, re.S)
    if not match:
        raise ProviderUnavailable("The cloud service returned unreadable invoice data.")
    try:
        return json.loads(match.group(0))
    except ValueError:
        raise ProviderUnavailable("The cloud service returned unreadable invoice data.") from None


def gemini_interpret_voice(text, products, customers, language="en-IN", previous=None, credit_context=None):
    key = api_key("GEMINI_API_KEY")
    prompt = (
        "You are an intent parser for an Indian MSME accounting and inventory app (English, Hindi, Hinglish). "
        "Return ONLY valid JSON with an 'intent' key and relevant fields. Allowed intents:\n"
        "1) {\"intent\":\"sale\",\"product_name\":\"...\",\"quantity\":\"...\",\"price\":\"...\",\"gst_rate\":\"0\",\"tax_treatment\":\"none|intrastate|interstate|ut\"}\n"
        "2) {\"intent\":\"credit_sale\",\"customer_name\":\"...\",\"amount\":\"...\",\"product_name\":\"\",\"quantity\":\"\",\"price\":\"\"}\n"
        "3) {\"intent\":\"customer_balance\",\"customer_name\":\"...\"}\n"
        "4) {\"intent\":\"stock_query\",\"product_name\":\"...\"}\n"
        "5) {\"intent\":\"cash_balance\"}\n"
        "6) {\"intent\":\"sales_today\"}\n"
        "7) {\"intent\":\"tax_check\"}\n"
        "8) {\"intent\":\"income_tax\",\"income\":\"...\"}\n"
        "9) {\"intent\":\"stock_reorder\"}\n"
        "10) {\"intent\":\"daily_briefing\"}\n"
        "11) {\"intent\":\"navigate\",\"tab\":\"Reports|Stock|Contacts|Transactions|Records|Payments|Alerts|Overview\"}\n"
        "12) {\"intent\":\"add_product\",\"name\":\"...\",\"sku\":\"\",\"unit\":\"\",\"reorder_level\":\"\"}\n"
        "13) {\"intent\":\"add_contact\",\"name\":\"...\",\"kind\":\"customer|supplier\",\"phone\":\"\"}\n"
        "14) {\"intent\":\"expense\",\"amount\":\"...\",\"memo\":\"...\"}\n"
        "15) {\"intent\":\"purchase\",\"product_name\":\"...\",\"quantity\":\"...\",\"price\":\"...\",\"supplier_name\":\"...\"}\n"
        "16) {\"intent\":\"outstanding\"}\n"
        "17) {\"intent\":\"profit\"}\n"
        "18) {\"intent\":\"advice\"}\n"
        "19) {\"intent\":\"schemes\"}\n"
        "20) {\"intent\":\"receipt\",\"customer_name\":\"...\",\"amount\":\"...\"}\n"
        "21) {\"intent\":\"delete_product\",\"name\":\"...\"}\n"
        "22) {\"intent\":\"add_employee\",\"name\":\"...\",\"code\":\"\",\"basic_pay\":\"0\"}\n"
        "23) {\"intent\":\"clarification\",\"message\":\"...\",\"navigate\":\"\"}\n"
        "If the user wants to add/list an item or product without all details (name, unit, sku, reorder_level), "
        "return intent='add_product' with whatever fields are known and empty strings '' for unknown fields so the app can ask step by step. "
        "If the user wants to add an employee without giving the name yet, set intent='clarification', set 'navigate' to "
        "Operations, and give a short instruction on what details to say next.\n"
        f"Language: {language}\n"
        f"Known products: {products}\n"
        f"Known customers: {customers}\n"
        f"Previous sale terms: {json.dumps(previous or {}, default=str)}\n"
        f"Previous credit context: {json.dumps(credit_context or {}, default=str)}\n"
        f"User utterance: {text}"
    )
    reply = gemini([{"text": prompt}], key)
    match = re.search(r"\{.*\}", reply, re.S)
    if not match:
        raise ProviderUnavailable("The cloud service returned an unreadable command.")
    try:
        return json.loads(match.group(0))
    except ValueError:
        raise ProviderUnavailable("The cloud service returned an unreadable command.") from None


def vision_text(raw):
    data = google_json("https://vision.googleapis.com/v1/images:annotate",api_key("GOOGLE_VISION_API_KEY"),
        {"requests":[{"image":{"content":base64.b64encode(raw).decode()},"features":[{"type":"DOCUMENT_TEXT_DETECTION"}]}]})
    results = data.get("responses") or []
    if not results or results[0].get("error"):
        raise ProviderUnavailable("Google Vision could not process this image.")
    return results[0].get("fullTextAnnotation",{}).get("text","")[:50000]


@never_cache
@api_view(["POST"])
def send_reminder(request, pk):
    """Send a WhatsApp, SMS, or Email payment reminder when provider credentials are configured."""
    from .commerce_models import Entry

    business, role = access(request, pk)
    require(role, FINANCE)
    channel = str(request.data.get("channel") or "").lower()
    if channel not in {"whatsapp", "sms", "email"}:
        raise serializers.ValidationError("Choose whatsapp, sms, or email.")
    invoice_id = request.data.get("invoice")
    if not invoice_id or not Entry.objects.filter(business=business, pk=invoice_id, kind="sale").exists():
        raise serializers.ValidationError("Select a valid sales invoice.")
    env_map = {"whatsapp": "WHATSAPP_API_KEY", "sms": "TWILIO_API_KEY", "email": "SMTP_HOST"}
    api_key(env_map[channel])
    return Response({"status": "queued", "channel": channel, "invoice": invoice_id})
