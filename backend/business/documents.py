import io
import re
import subprocess
from decimal import Decimal, InvalidOperation

from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .commerce import FINANCE, access, money, require
from .commerce_models import Contact, Product, ReviewedDocument


class ReviewedForm(serializers.ModelSerializer):
    content = serializers.CharField(max_length=50000)
    category = serializers.ChoiceField(choices=["invoice", "receipt", "statement", "tax estimate", "other"])

    class Meta:
        model = ReviewedDocument
        fields = ["id", "title", "category", "content", "created_at"]


def _clean_decimal(raw, fallback=""):
    if raw is None:
        return fallback
    text = re.sub(r"[^\d.]", "", str(raw))
    try:
        val = Decimal(text)
        return format(val, "f") if val >= 0 else fallback
    except (InvalidOperation, ValueError):
        return fallback


def parse_invoice_text(text, business):
    content = (text or "").strip()
    suppliers = list(Contact.objects.filter(business=business, kind="supplier").order_by("name"))
    products = list(Product.objects.filter(business=business).order_by("name"))

    supplier_id = ""
    supplier_name = ""
    lowered = content.lower()
    for sup in sorted(suppliers, key=lambda s: len(s.name), reverse=True):
        if sup.name and sup.name.lower() in lowered:
            supplier_id = str(sup.pk)
            supplier_name = sup.name
            break
    if not supplier_name:
        sup_match = re.search(r"(?:supplier|vendor|from|seller|m/s)\s*[:\-]\s*([^\n\r,;]+)", content, re.I)
        if sup_match:
            supplier_name = sup_match[1].strip()[:140]

    product_id = ""
    item_name = ""
    for prod in sorted(products, key=lambda p: max(len(p.name), len(p.sku)), reverse=True):
        if (prod.sku and re.search(rf"(?<!\w){re.escape(prod.sku)}(?!\w)", content, re.I)) or (
            prod.barcode and prod.barcode in content
        ) or (prod.name and prod.name.lower() in lowered):
            product_id = str(prod.pk)
            item_name = prod.name
            break

    quantity = ""
    unit_price = ""
    pair = re.search(r"(\d+(?:\.\d{1,3})?)\s*(?:pcs|packets?|kg|kilo|box(?:es)?|units?)?\s*[x×@]\s*₹?\s*(\d+(?:\.\d{1,2})?)", content, re.I)
    if pair:
        quantity = _clean_decimal(pair[1])
        unit_price = _clean_decimal(pair[2])
    else:
        qty_m = re.search(r"(?:qty|quantity|units?|मात्रा)\s*[:\-]?\s*(\d+(?:\.\d{1,3})?)", content, re.I)
        if qty_m:
            quantity = _clean_decimal(qty_m[1])
        price_m = re.search(r"(?:unit\s*price|rate|price|दर|कीमत)\s*[:\-₹\s]*(?:INR|Rs\.?|₹)?\s*(\d+(?:\.\d{1,2})?)", content, re.I)
        if price_m:
            unit_price = _clean_decimal(price_m[1])

    if not unit_price and quantity:
        total_m = re.search(r"(?:grand\s*total|invoice\s*total|total|कुल)\s*[:\-₹\s]*(?:INR|Rs\.?|₹)?\s*(\d+(?:,\d+)*(?:\.\d{1,2})?)", content, re.I)
        if total_m:
            try:
                total_val = Decimal(total_m[1].replace(",", ""))
                qty_val = Decimal(quantity)
                if qty_val > 0 and total_val > 0:
                    unit_price = format(money(total_val / qty_val), "f")
            except (InvalidOperation, ValueError):
                pass

    tax_treatment = "none"
    gst_rate = "0"
    if re.search(r"\bIGST\b", content, re.I):
        tax_treatment = "interstate"
    elif re.search(r"\bUTGST\b", content, re.I):
        tax_treatment = "ut"
    elif re.search(r"\b(?:CGST|SGST|GST)\b", content, re.I):
        tax_treatment = "intrastate"

    gst_m = re.search(r"\b(?:IGST|GST)\s*[:\-@]?\s*(\d+(?:\.\d{1,2})?)\s*%", content, re.I)
    if gst_m:
        gst_rate = _clean_decimal(gst_m[1], "0")
    else:
        cgst_m = re.search(r"\bCGST\s*[:\-@]?\s*(\d+(?:\.\d{1,2})?)\s*%", content, re.I)
        sgst_m = re.search(r"\b(?:SGST|UTGST)\s*[:\-@]?\s*(\d+(?:\.\d{1,2})?)\s*%", content, re.I)
        if cgst_m and sgst_m:
            gst_rate = format(Decimal(cgst_m[1]) + Decimal(sgst_m[1]), "f")
        elif cgst_m or sgst_m:
            gst_rate = _clean_decimal((cgst_m or sgst_m)[1], "0")
    if gst_rate in ("0", "0.0", "0.00", ""):
        tax_treatment = "none"

    memo = f"Invoice from {supplier_name}" if supplier_name else "Purchase from reviewed invoice"
    return {
        "supplier_id": supplier_id,
        "supplier_name": supplier_name,
        "product_id": product_id,
        "item_name": item_name,
        "quantity": quantity or "1",
        "unit_price": unit_price,
        "gst_rate": gst_rate,
        "tax_treatment": tax_treatment,
        "memo": memo[:250],
    }


@never_cache
@api_view(["GET", "POST"])
def documents(request, pk):
    business, role = access(request, pk)
    require(role, FINANCE)
    if request.method == "GET":
        return Response(ReviewedForm(ReviewedDocument.objects.filter(business=business).order_by("-id")[:100], many=True).data)
    form = ReviewedForm(data=request.data)
    form.is_valid(raise_exception=True)
    form.save(business=business, reviewer=request.user)
    return Response(form.data, status=201)


@never_cache
@api_view(["POST"])
def extract(request, pk):
    from PIL import Image, ImageOps, UnidentifiedImageError
    from .cloud import api_key, vision_text

    business, role = access(request, pk)
    require(role, FINANCE)
    cloud = request.data.get("provider") == "google"
    if cloud:
        api_key("GOOGLE_VISION_API_KEY")
    photo = request.FILES.get("image")
    if not photo or photo.size > 5_000_000:
        raise serializers.ValidationError("Select a JPEG or PNG up to 5 MB.")
    try:
        with Image.open(photo, formats=["JPEG", "PNG"]) as source:
            if source.width * source.height > 8_000_000:
                raise serializers.ValidationError("Use an image of up to eight megapixels.")
            clean = ImageOps.exif_transpose(source).convert("L")
            buffer = io.BytesIO()
            clean.save(buffer, format="PNG")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise serializers.ValidationError("Unable to read this image.")
    if cloud:
        text = vision_text(buffer.getvalue())
        return Response({"text": text, "extracted": parse_invoice_text(text, business)})
    try:
        result = subprocess.run(["tesseract", "stdin", "stdout", "-l", "eng+hin"], input=buffer.getvalue(),
                                capture_output=True, timeout=30, check=True)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError, OSError):
        return Response({"detail": "Extraction unavailable. Enter the text manually."}, status=503)
    text = result.stdout.decode("utf-8").strip()[:50000]
    return Response({"text": text, "extracted": parse_invoice_text(text, business)})


@never_cache
@api_view(["POST"])
def parse_document(request, pk):
    from .cloud import gemini_invoice_fields

    business, role = access(request, pk)
    require(role, FINANCE)
    text = serializers.CharField(max_length=50000).run_validation(request.data.get("text"))
    parsed = parse_invoice_text(text, business)
    if request.data.get("provider") == "gemini":
        suppliers = list(Contact.objects.filter(business=business, kind="supplier").values("id", "name"))
        products = list(Product.objects.filter(business=business).values("id", "name", "sku"))
        ai = gemini_invoice_fields(text, products, suppliers)
        sup_name = str(ai.get("supplier_name") or parsed["supplier_name"]).strip()
        sup_match = next((s for s in suppliers if s["name"].lower() == sup_name.lower()), None)
        item_name = str(ai.get("item_name") or parsed["item_name"]).strip()
        prod_match = next(
            (p for p in products if p["sku"].lower() == item_name.lower() or p["name"].lower() == item_name.lower()),
            None,
        )
        treatment = str(ai.get("tax_treatment") or parsed["tax_treatment"]).lower()
        if treatment not in {"none", "intrastate", "interstate", "ut"}:
            treatment = parsed["tax_treatment"]
        parsed = {
            "supplier_id": str(sup_match["id"]) if sup_match else parsed["supplier_id"],
            "supplier_name": sup_name,
            "product_id": str(prod_match["id"]) if prod_match else parsed["product_id"],
            "item_name": item_name,
            "quantity": _clean_decimal(ai.get("quantity"), parsed["quantity"]) or parsed["quantity"],
            "unit_price": _clean_decimal(ai.get("unit_price"), parsed["unit_price"]) or parsed["unit_price"],
            "gst_rate": _clean_decimal(ai.get("gst_rate"), parsed["gst_rate"]) or parsed["gst_rate"],
            "tax_treatment": treatment,
            "memo": str(ai.get("memo") or parsed["memo"])[:250],
        }
    return Response({"extracted": parsed})
