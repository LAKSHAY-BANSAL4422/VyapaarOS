"""Key-free workspace commands with optional Gemini natural-language parsing."""
import json
import os
import re
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from typing import TypedDict
from uuid import uuid4

from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .commerce import FINANCE, Operation, TRADING, ZERO, access, money, require
from .commerce_models import Attendance, Contact, Employee, Entry, Posting, Product
from .reports import daily_briefing_summary, gst_audit_summary, stock_reorder_summary
from .tax import VERSION as TAX_VERSION, calculate as calculate_income_tax


class SaleState(TypedDict, total=False):
    previous: dict
    business_id: int
    text: str
    quantity: str
    product_name: str
    price: str
    product_id: int
    contact_id: int
    contact_name: str
    new_customer: str
    settlement: str
    clarification: str
    proposal: dict
    hindi: bool


class SaleTerms(serializers.Serializer):
    product_name = serializers.CharField(max_length=140)
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))
    price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    contact_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    contact_name = serializers.CharField(max_length=140, required=False, allow_blank=True)
    new_customer = serializers.CharField(max_length=140, required=False, allow_blank=True)
    settlement = serializers.ChoiceField(choices=["cash", "credit"], required=False, default="cash")


class CreditContext(serializers.Serializer):
    contact_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    contact_name = serializers.CharField(max_length=140)
    new_customer = serializers.BooleanField(required=False, default=False)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))


UNITS = r"(?:packets?|पैकेट|kg|kilo|किलो|box(?:es)?|pieces?|pcs|bags?|units?|बोतल|bottles?)"
UDHAAR_WORDS = r"(?:udhaar|udhar|udhaari|udhari|credit|khata|उधार|उधारी)"
RUPEE_WORDS = r"(?:rupaye|rupees?|rs\.?|inr|रुपये|रुपए|रुपया)"
NUMBER_WORDS = {
    "ek": "1", "एक": "1", "one": "1",
    "दो": "2", "two": "2",
    "teen": "3", "तीन": "3", "three": "3",
    "char": "4", "चार": "4", "four": "4",
    "paanch": "5", "panch": "5", "पांच": "5", "पाँच": "5", "five": "5",
    "chhah": "6", "छह": "6", "six": "6",
    "saat": "7", "सात": "7", "seven": "7",
    "aath": "8", "आठ": "8", "eight": "8",
    "nau": "9", "नौ": "9", "nine": "9",
    "das": "10", "दस": "10", "ten": "10",
    "bees": "20", "बीस": "20", "twenty": "20",
    "tees": "30", "तीस": "30", "thirty": "30",
    "pachas": "50", "पचास": "50", "fifty": "50",
    "one hundred": "100", "sau": "100", "सौ": "100",
    "one thousand": "1000", "hazaar": "1000", "hazar": "1000", "हज़ार": "1000", "हजार": "1000",
}


def normalize_numbers(text):
    cleaned = text.translate(str.maketrans("०१२३४५६७८९", "0123456789")).strip(" .!?।,")
    cleaned = re.sub(r"(?<=\d),(?=\d)", "", cleaned)
    pattern = r"(?<!\w)(" + "|".join(sorted(map(re.escape, NUMBER_WORDS), key=len, reverse=True)) + r")(?!\w)"
    cleaned = re.sub(pattern, lambda m: NUMBER_WORDS[m[0].lower()], cleaned, flags=re.I)
    return re.sub(r"\s+", " ", cleaned).strip()


def canonical_product_name(name):
    cleaned = re.sub(rf"^{UNITS}\s+(?:of\s+)?", "", name.strip(), flags=re.I).strip()
    if cleaned.lower() in {"chawal", "chaawal", "चावल", "राइस"}:
        return "rice"
    return cleaned


def resolve_customer(business, name):
    query = re.sub(r"^(?:mr\.?|ms\.?|mrs\.?|shri|श्री)\s+", "", name.strip(), flags=re.I)
    customers = Contact.objects.filter(business=business, kind="customer")
    exact = list(customers.filter(name__iexact=query)[:2])
    if len(exact) == 1:
        return exact[0], None
    partial = list(customers.filter(name__icontains=query)[:2])
    if len(partial) == 1:
        return partial[0], None
    if len(partial) > 1 or len(exact) > 1:
        return None, "एक से अधिक ग्राहक मिले। पूरा नाम लिखें।"
    return None, None


def interpret(state):
    text = normalize_numbers(state["text"])
    previous = state.get("previous") or {}
    if previous:
        qty_only = re.fullmatch(
            rf"(?:change\s+)?(?:quantity|qty|मात्रा)(?:\s+to)?\s+(\d+(?:\.\d{{1,3}})?)(?:\s*{UNITS})?(?:\s+kar\s*do)?",
            text, re.I,
        )
        if not qty_only:
            qty_only = re.fullmatch(rf"(\d+(?:\.\d{{1,3}})?)\s+{UNITS}(?:\s+kar\s*do)?", text, re.I)
        price_only = re.fullmatch(
            rf"(?:change\s+)?(?:price|rate|दाम|कीमत)(?:\s+to)?\s+₹?\s*(\d+(?:\.\d{{1,2}})?)(?:\s*{RUPEE_WORDS})?(?:\s+kar\s*do)?",
            text, re.I,
        )
        if not price_only:
            price_only = re.fullmatch(rf"₹?\s*(\d+(?:\.\d{{1,2}})?)\s*{RUPEE_WORDS}(?:\s+(?:per|प्रति)\s+\w+)?(?:\s+kar\s*do)?", text, re.I)
        prod_only = re.fullmatch(r"(?:change\s+)?(?:product|sku|item|उत्पाद)(?:\s+to)?\s+(.+)", text, re.I)
        if qty_only or price_only or prod_only:
            field, value = (
                ("quantity", qty_only[1]) if qty_only
                else ("price", price_only[1]) if price_only
                else ("product_name", canonical_product_name(prod_only[1]))
            )
            fields = SaleTerms(data={**previous, field: value})
            fields.is_valid(raise_exception=True)
            return dict(fields.data)

    patterns = [
        rf"(?:(?:sell|बेचें|बेचा|becha|beche)\s+)?(\d+(?:\.\d{{1,3}})?)\s+(.+?)\s+(?:at|@|दर|for)\s+₹?\s*(\d+(?:\.\d{{1,2}})?)(?:\s*{RUPEE_WORDS})?(?:\s+(?:each|per\s+{UNITS}))?",
        rf"(?:(?:aaj|आज)\s+)?(\d+(?:\.\d{{1,3}})?)\s+{UNITS}\s+(.+?)\s+(?:at\s+)?₹?\s*(\d+(?:\.\d{{1,2}})?)\s*{RUPEE_WORDS}?(?:\s+(?:per|प्रति|mein|me|में)\s+{UNITS}|\s+(?:mein|me|में))?\s+(?:beche|becha|bech\s+diye|बेचे|बेचा)",
        rf"(?:(?:aaj|आज)\s+)?(\d+(?:\.\d{{1,3}})?)\s+(.+?)\s+₹?\s*(\d+(?:\.\d{{1,2}})?)\s*{RUPEE_WORDS}\s*(?:(?:mein|me|में)\s+)?(?:beche|becha|bech\s+diye|बेचे|बेचा)?",
    ]
    for pattern in patterns:
        match = re.fullmatch(pattern, text, re.I)
        if match:
            terms = {
                "quantity": match[1],
                "product_name": canonical_product_name(match[2]),
                "price": match[3],
                "settlement": state.get("settlement", "cash"),
            }
            if state.get("contact_id"):
                terms["contact_id"] = state["contact_id"]
                terms["contact_name"] = state.get("contact_name", "")
            if state.get("new_customer"):
                terms["new_customer"] = state["new_customer"]
            return terms

    return {
        "clarification": "मात्रा, उत्पाद और कीमत बताएं, जैसे: आज 10 पैकेट चावल 100 रुपये बेचे।"
        if state.get("hindi")
        else "Say the quantity, product and unit price, for example: sell 2 TEA at 50."
    }


def resolve_product(state):
    name = state["product_name"]
    products = Product.objects.filter(business_id=state["business_id"])
    matches = list(products.filter(Q(sku__iexact=name) | Q(name__iexact=name)).values_list("pk", flat=True)[:2])
    if not matches:
        matches = list(products.filter(name__icontains=name).values_list("pk", flat=True)[:2])
    if len(matches) != 1:
        return {
            "clarification": "कौन सा उत्पाद? स्टॉक में दिखाया गया SKU लिखें।"
            if state.get("hindi")
            else "Which product? Use its unique SKU from Stock in your command."
        }
    return {"product_id": matches[0]}


def propose(state):
    settlement = state.get("settlement", "cash")
    contact_id = state.get("contact_id")
    new_customer = state.get("new_customer", "")
    memo = "Confirmed from credit voice command" if settlement == "credit" else "Confirmed from sale command"
    payload = {
        "kind": "sale",
        "settlement": settlement,
        "request_id": str(uuid4()),
        "memo": memo,
        "lines": [{"product": state["product_id"], "quantity": state["quantity"], "unit_price": state["price"]}],
    }
    if settlement == "credit":
        if contact_id:
            payload["contact"] = contact_id
        elif new_customer:
            payload["new_customer"] = new_customer
    product = Product.objects.get(business_id=state["business_id"], pk=state["product_id"])
    batches = list(product.batches.filter(quantity__gt=0).order_by("expiry", "code"))
    if batches:
        needed = Decimal(state["quantity"])
        unassigned = product.quantity - sum(b.quantity for b in batches)
        lines = []
        today = timezone.localdate()
        for batch in batches:
            if needed <= 0:
                break
            if batch.expiry and batch.expiry < today:
                continue
            taking = min(needed, batch.quantity)
            lines.append({"product": product.pk, "quantity": str(taking), "unit_price": state["price"], "batch_code": batch.code})
            needed -= taking
        if needed > unassigned:
            return {
                "clarification": "बिक्री के लिए पर्याप्त वैध स्टॉक उपलब्ध नहीं है।"
                if state.get("hindi")
                else "There is insufficient unexpired stock for this sale."
            }
        if needed:
            lines.append({"product": product.pk, "quantity": str(needed), "unit_price": state["price"]})
        payload["lines"] = lines
    form = Operation(data=payload)
    form.is_valid(raise_exception=True)
    return {"proposal": payload}


@lru_cache(maxsize=1)
def sale_graph():
    from langgraph.graph import END, START, StateGraph
    graph = StateGraph(SaleState)
    for name, node in [("interpret", interpret), ("resolve_product", resolve_product), ("prepare", propose)]:
        graph.add_node(name, node)
    graph.add_edge(START, "interpret")
    graph.add_conditional_edges("interpret", lambda s: END if s.get("clarification") else "resolve_product")
    graph.add_conditional_edges("resolve_product", lambda s: END if s.get("clarification") else "prepare")
    graph.add_edge("prepare", END)
    return graph.compile()


def format_briefing(business, hindi):
    setup = getattr(business, "setup", None)
    cur = setup.currency if setup else "INR"
    info = daily_briefing_summary(business)
    if hindi:
        return (
            f"आज की शुद्ध बिक्री {cur} {info['today_sales']:.2f} है। "
            f"नकद और बैंक बदलाव {cur} {info['today_cash_change']:.2f}। "
            f"{info['overdue_count']} अतिदेय दस्तावेज़ और {info['low_stock_count']} उत्पाद रीऑर्डर स्तर पर या नीचे हैं।"
        )
    return (
        f"Today's sales are {cur} {info['today_sales']:.2f}. "
        f"Cash and bank movement is {cur} {info['today_cash_change']:.2f}. "
        f"{info['overdue_count']} overdue documents, and {info['low_stock_count']} products at or below reorder level."
    )


def build_credit_draft_response(business, customer_name, raw_amount, hindi):
    try:
        amount = money(Decimal(str(raw_amount)))
    except (InvalidOperation, ValueError):
        return None
    if amount <= 0:
        return Response({"clarification": "उधार की राशि 0 से अधिक होनी चाहिए।" if hindi else "Credit amount must be positive."})
    customer, error = resolve_customer(business, customer_name)
    if error:
        return Response({"clarification": error})
    display_name = customer.name if customer else customer_name.strip().title()
    payload = {
        "kind": "sale",
        "settlement": "credit",
        "amount": format(amount, "f"),
        "request_id": str(uuid4()),
        "memo": f"Udhaar recorded via voice ({display_name})",
    }
    if customer:
        payload["contact"] = customer.pk
    else:
        payload["new_customer"] = display_name
    return Response({
        "proposal": payload,
        "credit_context": {
            "contact_id": customer.pk if customer else None,
            "contact_name": display_name,
            "new_customer": customer is None,
            "amount": format(amount, "f"),
        },
    })


def handle_credit_command(business, question, hindi):
    cleaned = re.sub(r"^(?:please|bhai|ji|sir|aaj|abhi)\s+", "", question.strip(), flags=re.I)
    credit_patterns = [
        rf"^(.+?)\s+(?:ke\s+naam|ke\s+khate\s+m(?:e|ein)|के\s+नाम|ko|को)\s+₹?\s*(\d+(?:\.\d{{1,2}})?)\s*{RUPEE_WORDS}?\s*(?:ka\s+)?{UDHAAR_WORDS}\s*(?:likho|likh\s*do|daal\s*do|likhna|karo|लिखो|लिख\s*दो|दर्ज\s*करो)?$",
        rf"^(?:write|add|record|likho)?\s*{UDHAAR_WORDS}\s+₹?\s*(\d+(?:\.\d{{1,2}})?)\s*{RUPEE_WORDS}?\s+(?:to|for|ko|ke\s+naam|को)\s+(.+)$",
        rf"^(.+?)\s+₹?\s*(\d+(?:\.\d{{1,2}})?)\s*{RUPEE_WORDS}?\s+{UDHAAR_WORDS}(?:\s+(?:likho|likh\s*do|karo|लिखो))?$",
    ]
    for idx, pattern in enumerate(credit_patterns):
        match = re.fullmatch(pattern, cleaned, re.I)
        if not match:
            continue
        customer_name = match[2 if idx == 1 else 1].strip()
        raw_amount = match[1 if idx == 1 else 2].strip()
        resp = build_credit_draft_response(business, customer_name, raw_amount, hindi)
        if resp is not None:
            return resp
    return None


def handle_credit_sale_with_product(business, text, hindi):
    match = re.fullmatch(
        rf"^(.+?)\s+(?:ko|को|to)\s+(.+?)\s+(?:on\s+)?{UDHAAR_WORDS}(?:\s+(?:becho|beche|bech\s+do|sell|बेचो|बेचे))?$",
        text, re.I,
    )
    if not match:
        match = re.fullmatch(rf"^(?:sell|बेचें)\s+(.+?)\s+to\s+(.+?)\s+(?:on\s+)?{UDHAAR_WORDS}$", text, re.I)
        if not match:
            return None
        sale_part, customer_name = match[1].strip(), match[2].strip()
    else:
        customer_name, sale_part = match[1].strip(), match[2].strip()
    customer, error = resolve_customer(business, customer_name)
    if error:
        return {"clarification": error}
    return {
        "sale_part": sale_part,
        "contact_id": customer.pk if customer else None,
        "contact_name": customer.name if customer else customer_name.strip().title(),
        "new_customer": "" if customer else customer_name.strip().title(),
    }


def stock_query_response(business, name, hindi):
    products = list(Product.objects.filter(business=business).filter(Q(sku__iexact=name) | Q(name__iexact=name))[:2])
    if not products:
        products = list(Product.objects.filter(business=business, name__icontains=name)[:2])
    if len(products) != 1:
        return Response({"clarification": "उत्पाद का सही SKU लिखें।" if hindi else "Use the unique SKU shown in Stock."})
    product = products[0]
    answer = f"{product.name} · {product.quantity} {product.unit}"
    return Response({"answer": answer + (" उपलब्ध।" if hindi else " on hand.")})


def cash_or_sales_response(business, role, kind, hindi):
    require(role, FINANCE)
    setup = getattr(business, "setup", None)
    if not setup:
        return Response({"clarification": "पहले व्यवसाय सेटअप पूरा करें।" if hindi else "Complete business setup first."})
    postings = Posting.objects.filter(entry__business=business)
    if kind == "cash":
        amount = postings.filter(account="cash").aggregate(net=Sum("amount"))["net"]
        if amount is None:
            amount = ZERO if Entry.objects.filter(business=business).exists() else setup.opening_cash
        label = "नकद शेष" if hindi else "Cash balance"
    else:
        amount = -(postings.filter(account="sales", entry__date=timezone.localdate()).aggregate(net=Sum("amount"))["net"] or ZERO)
        label = "आज की शुद्ध बिक्री" if hindi else "Today's net sales"
    return Response({"answer": f"{label} · {setup.currency} {money(amount):.2f}"})


def customer_balance_response(business, name, hindi):
    setup = getattr(business, "setup", None)
    cur = setup.currency if setup else "INR"
    customer, error = resolve_customer(business, name)
    if error:
        return Response({"clarification": error})
    if customer is None:
        return Response({
            "answer": f"'{name}' का कोई उधार रिकॉर्ड नहीं मिला ({cur} 0.00)।"
            if hindi
            else f"No credit balance recorded for '{name}' yet ({cur} 0.00)."
        })
    due = Posting.objects.filter(
        entry__business=business, entry__contact=customer, account="receivables"
    ).aggregate(net=Sum("amount"))["net"] or ZERO
    if hindi:
        return Response({"answer": f"{customer.name} · बकाया उधार {cur} {money(due):.2f}।"})
    return Response({"answer": f"{customer.name} · Outstanding balance {cur} {money(due):.2f}."})


def reorder_response(business, hindi):
    restock, low_items = stock_reorder_summary(business, timezone.localdate())
    if hindi:
        low_part = (
            "कम स्टॉक: " + ", ".join(f"{p['name']} ({p['quantity']} {p['unit']}, रीऑर्डर {p['reorder_level']})" for p in low_items)
            if low_items else "सभी उत्पाद रीऑर्डर स्तर से ऊपर हैं।"
        )
        plan_items = [p for p in restock if Decimal(p["suggested_units"]) > 0]
        plan_part = (
            " सुझावित रीऑर्डर: " + ", ".join(f"{p['name']} · {p['suggested_units']} {p['unit']}" for p in plan_items)
            if plan_items else ""
        )
        return Response({"answer": f"{low_part}{plan_part}"})
    low_part = (
        "Low stock: " + ", ".join(f"{p['name']} ({p['quantity']} {p['unit']} on hand, reorder at {p['reorder_level']})" for p in low_items) + "."
        if low_items else "All products are above reorder level."
    )
    plan_items = [p for p in restock if Decimal(p["suggested_units"]) > 0]
    plan_part = (
        " Suggested reorder: " + ", ".join(f"{p['name']} · {p['suggested_units']} {p['unit']}" for p in plan_items) + "."
        if plan_items else ""
    )
    return Response({"answer": f"{low_part}{plan_part}"})


def income_tax_response(business, role, raw_income, is_lakh, hindi):
    require(role, FINANCE)
    setup = getattr(business, "setup", None)
    if not setup or setup.constitution != "Sole proprietorship" or setup.currency != "INR":
        return Response({"clarification": "आयकर जाँच केवल INR एकल स्वामित्व व्यवसाय के लिए है।" if hindi else "Income tax check supports INR sole proprietorships only."})
    try:
        raw_num = Decimal(str(raw_income))
    except (InvalidOperation, ValueError):
        return Response({"clarification": "सही आय राशि लिखें।" if hindi else "Enter a valid income amount."})
    if is_lakh:
        raw_num *= Decimal("100000")
    income = raw_num.quantize(Decimal("1"))
    if income < 0 or income > 5000000 or income % 10:
        return Response({"clarification": "0 से 50,00,000 के बीच 10 के गुणज में आय लिखें।" if hindi else "Enter taxable income up to 50,00,000 rounded to the nearest 10."})
    calc = calculate_income_tax(income)
    if hindi:
        return Response({"answer": f"आय ₹{income} पर अनुमानित आयकर ₹{calc['estimate']} (छूट ₹{calc['rebate']}, सेस ₹{calc['cess']}, {TAX_VERSION})।"})
    return Response({"answer": f"Estimated income tax on ₹{income} is ₹{calc['estimate']} (rebate ₹{calc['rebate']}, cess ₹{calc['cess']}, {TAX_VERSION})."})


def gst_check_response(business, role, hindi):
    require(role, FINANCE)
    setup = getattr(business, "setup", None)
    cur = setup.currency if setup else "INR"
    today = timezone.localdate()
    audit = gst_audit_summary(business, today.replace(day=1), today)
    if hindi:
        return Response({
            "answer": f"इस महीने की GST जाँच: दर्ज आउटपुट GST {cur} {audit['output']:.2f}, पुनः गणना {cur} {audit['recalculated']:.2f}, अंतर {cur} {audit['posting_difference']:.2f}। इनपुट GST {cur} {audit['input_recorded']:.2f}।"
        })
    return Response({
        "answer": f"GST verification (this month): Posted output GST {cur} {audit['output']:.2f}, recalculated {cur} {audit['recalculated']:.2f}, difference {cur} {audit['posting_difference']:.2f}. Purchase input GST {cur} {audit['input_recorded']:.2f}."
    })


def handle_book_queries(business, role, question, hindi):
    setup = getattr(business, "setup", None)

    balance_match = re.fullmatch(
        rf"(?:(?:customer\s+balance|dues\s+of|balance\s+of)\s+(.+)|(.+?)\s+(?:ka\s+(?:{UDHAAR_WORDS}|balance|hisab)(?:\s+kitna(?:\s+hai)?)?|ke\s+naam\s+kitna\s+{UDHAAR_WORDS}(?:\s+hai)?|ka\s+kitna\s+(?:{UDHAAR_WORDS}|baki|baaki)(?:\s+hai)?|dues|balance|का\s+उधार(?:\s+कितना\s+है)?|का\s+बकाया(?:\s+कितना\s+है)?))",
        question, re.I,
    )
    if balance_match:
        name = (balance_match[1] or balance_match[2]).strip()
        if name.casefold() not in {"cash", "bank", "cash on hand"}:
            return customer_balance_response(business, name, hindi)

    if re.fullmatch(
        r"(?:stock\s+reorder|reorder(?:\s+(?:status|plan|check|list))?|what\s+(?:needs?|to)\s+reorder|low\s+stock|stock\s+plan|reorder\s+questions?|restock|kya\s+mangwana\s+hai|kaunsa\s+maal\s+kam\s+hai|stock\s+kam\s+kya\s+hai|kya\s+khatam\s+ho\s+raha\s+hai|रीऑर्डर|कम\s+स्टॉक|क्या\s+मंगवाना\s+है)",
        question, re.I,
    ):
        return reorder_response(business, hindi)

    income_match = re.fullmatch(
        r"(?:income\s+tax|tax\s+check|tax)\s+(?:on|for|estimate)?\s*₹?\s*(\d+(?:\.\d{1,2})?)\s*(lakh|lac)?(?:\s+par)?",
        question, re.I,
    )
    if not income_match:
        income_match = re.fullmatch(r"₹?\s*(\d+(?:\.\d{1,2})?)\s*(lakh|lac)?\s+(?:par|on)\s+(?:income\s+)?tax(?:\s+kitna(?:\s+hai)?)?", question, re.I)
    if income_match:
        return income_tax_response(business, role, income_match[1], bool(income_match[2]), hindi)

    if re.fullmatch(
        r"(?:tax\s+(?:check|verification|verify)|verify\s+(?:gst|tax)|gst\s+(?:check|verification|verify|status|audit)|gst\s+kitna(?:\s+hai)?|tax\s+verify\s+karo|gst\s+verify\s+karo|जीएसटी\s+जांच|टैक्स\s+जांच)",
        question, re.I,
    ):
        return gst_check_response(business, role, hindi)

    if re.fullmatch(
        r"(?:daily\s+briefing|briefing|today(?:'s|s)?\s+briefing|aaj\s+ka\s+(?:briefing|hisab)|aaj\s+ki\s+report|briefing\s+sunao|दैनिक\s+ब्रीफिंग|आज\s+का\s+(?:हाल|हिसाब))",
        question, re.I,
    ):
        require(role, FINANCE)
        if not setup:
            return Response({"clarification": "पहले व्यवसाय सेटअप पूरा करें।" if hindi else "Complete business setup first."})
        return Response({"answer": format_briefing(business, hindi)})

    return None


# ----- Full dashboard voice control -----

TAB_MAP = {
    "reports": "Reports", "report": "Reports", "रिपोर्ट": "Reports", "analytics": "Reports",
    "stock": "Stock", "inventory": "Stock", "स्टॉक": "Stock", "maal": "Stock",
    "contacts": "Contacts", "contact": "Contacts", "संपर्क": "Contacts",
    "transactions": "Transactions", "transaction": "Transactions", "लेनदेन": "Transactions",
    "records": "Records", "record": "Records", "रिकॉर्ड": "Records", "history": "Records",
    "trial balance": "Trial balance",
    "tax check": "Tax check", "tax": "Tax check",
    "operations": "Operations", "payroll": "Operations", "पेरोल": "Operations",
    "documents": "Documents", "document": "Documents", "दस्तावेज़": "Documents",
    "offline": "Offline", "ऑफलाइन": "Offline",
    "payments": "Payments", "payment": "Payments", "भुगतान": "Payments", "bank": "Payments",
    "alerts": "Alerts", "alert": "Alerts", "अलर्ट": "Alerts", "notifications": "Alerts",
    "team": "Team", "members": "Team", "टीम": "Team",
    "overview": "Overview", "dashboard": "Overview", "home": "Overview",
    "voice": "Voice assistant", "voice assistant": "Voice assistant",
}

STOCK_ROLE = FINANCE | {"stock"}


def handle_navigation(question, hindi):
    """Return a navigate instruction when the user wants to switch tabs."""
    match = re.fullmatch(
        r"(?:show|open|go\s+to|switch\s+to|navigate\s+to|view|dikhao|दिखाओ|खोलो|show\s+me|dekho)\s+(.+?)(?:\s+(?:tab|section|page))?",
        question, re.I,
    )
    if not match:
        match = re.fullmatch(r"(.+?)\s+(?:dikhao|dikha\s+do|दिखाओ|दिखा\s+दो|kholo|खोलो|open\s+karo|kholna)", question, re.I)
    if not match:
        return None
    target = match[1].strip().lower()
    tab = TAB_MAP.get(target)
    if tab:
        return Response({"navigate": tab, "answer": f"{tab} खोल रहे हैं।" if hindi else f"Opening {tab}."})
    return None


def handle_add_product_command(business, role, question, hindi):
    """Create a product via voice: 'add product Rice SKU RICE unit packet reorder 10'."""
    match = re.fullmatch(
        r"(?:add|create|new|नया|जोड़ो|जोड़ें)\s+(?:product|item|उत्पाद|प्रोडक्ट|maal)\s+(.+?)(?:\s+(?:SKU|sku)\s+(\S+))?(?:\s+(?:unit|इकाई)\s+(\S+))?(?:\s+(?:reorder|रीऑर्डर)\s+(\d+))?",
        question, re.I,
    )
    if not match:
        return None
    require(role, STOCK_ROLE)
    name = match[1].strip()
    sku = (match[2] or name.split()[0][:8]).strip().upper()
    unit = (match[3] or "piece").strip()
    reorder = match[4] or "0"
    if Product.objects.filter(business=business, sku=sku).exists():
        return Response({"clarification": f"SKU {sku} पहले से मौजूद है।" if hindi else f"SKU {sku} already exists."})
    Product.objects.create(business=business, name=name, sku=sku, unit=unit, reorder_level=Decimal(reorder))
    return Response({"created": "product", "answer": f"उत्पाद '{name}' (SKU: {sku}) जोड़ा गया।" if hindi else f"Product '{name}' (SKU: {sku}) added successfully."})


def handle_delete_product_command(business, role, question, hindi):
    """Delete a product via voice: 'delete product Sugar' or 'remove item RICE'."""
    match = re.fullmatch(
        r"(?:delete|remove|hatao|हटाओ|मिटाओ)\s+(?:the\s+)?(?:product|item|उत्पाद|प्रोडक्ट|maal)\s+(.+)",
        question, re.I,
    )
    if not match:
        return None
    require(role, STOCK_ROLE)
    target = canonical_product_name(match[1].strip())
    products = list(Product.objects.filter(business=business).filter(Q(sku__iexact=target) | Q(name__iexact=target))[:2])
    if not products:
        products = list(Product.objects.filter(business=business, name__icontains=target)[:2])
    if len(products) != 1:
        return Response({"clarification": f"उत्पाद '{target}' नहीं मिला।" if hindi else f"Product '{target}' not found."})
    product = products[0]
    if product.stockline_set.exists():
        return Response({"clarification": f"'{product.name}' के लेन-देन दर्ज हैं, इसलिए इसे हटाया नहीं जा सकता।" if hindi else f"Cannot delete '{product.name}' because it has recorded transactions."})
    name = product.name
    product.delete()
    return Response({"created": "product", "answer": f"उत्पाद '{name}' हटाया गया।" if hindi else f"Product '{name}' deleted."})


def handle_add_employee_command(business, role, question, hindi):
    """Create an employee via voice: 'add employee Ravi salary 12000'."""
    match = re.fullmatch(
        r"(?:add|create|new|hire|नया|जोड़ो|जोड़ें)\s+(?:an?\s+)?(?:employee|staff|worker|कर्मचारी|स्टाफ)\s+(.+?)(?:\s+(?:code|कोड)\s+(\S+))?(?:\s+(?:salary|pay|basic_pay|वेतन)\s+₹?\s*(\d+(?:\.\d{1,2})?))?",
        question, re.I,
    )
    if not match:
        return None
    require(role, FINANCE)
    name = match[1].strip()
    code = (match[2] or "").strip().upper()
    if not code:
        idx = Employee.objects.filter(business=business).count() + 1
        code = f"EMP{idx}"
        while Employee.objects.filter(business=business, code=code).exists():
            idx += 1
            code = f"EMP{idx}"
    elif Employee.objects.filter(business=business, code=code).exists():
        return Response({"clarification": f"Employee code {code} already exists."})
    pay = money(Decimal(match[3] or "0"))
    Employee.objects.create(business=business, name=name, code=code, basic_pay=pay)
    return Response({"created": "employee", "answer": f"कर्मचारी '{name}' (कोड: {code}) जोड़ा गया।" if hindi else f"Employee '{name}' (Code: {code}, Pay: {pay}) added."})


def with_agent(resp, agent):
    """Attach the active specialized agent name to a Response."""
    if isinstance(resp, Response) and isinstance(resp.data, dict) and "agent" not in resp.data:
        resp.data["agent"] = agent
    return resp


HSN_SAC_TABLE = {
    "rice": ("1006", "5% (packaged/labelled) or 0% (unbranded)", "Goods (HSN)"),
    "wheat": ("1001", "5% (packaged) or 0% (unbranded)", "Goods (HSN)"),
    "atta": ("1101", "5% (packaged) or 0% (unbranded)", "Goods (HSN)"),
    "flour": ("1101", "5% (packaged) or 0% (unbranded)", "Goods (HSN)"),
    "sugar": ("1701", "5%", "Goods (HSN)"),
    "tea": ("0902", "5%", "Goods (HSN)"),
    "coffee": ("0901", "5%", "Goods (HSN)"),
    "milk": ("0401", "0% (fresh) / 5% (condensed)", "Goods (HSN)"),
    "oil": ("1512", "5%", "Goods (HSN)"),
    "dal": ("0713", "5% (packaged) or 0% (unbranded)", "Goods (HSN)"),
    "pulses": ("0713", "5% (packaged) or 0% (unbranded)", "Goods (HSN)"),
    "spices": ("0910", "5%", "Goods (HSN)"),
    "masala": ("0910", "5%", "Goods (HSN)"),
    "biscuit": ("1905", "18%", "Goods (HSN)"),
    "snacks": ("2106", "12% - 18%", "Goods (HSN)"),
    "soap": ("3401", "18%", "Goods (HSN)"),
    "shampoo": ("3305", "18%", "Goods (HSN)"),
    "medicine": ("3004", "12% (5% for life-saving)", "Goods (HSN)"),
    "garment": ("6203", "5% (<= INR 1000) / 12% (> INR 1000)", "Goods (HSN)"),
    "clothes": ("6203", "5% (<= INR 1000) / 12% (> INR 1000)", "Goods (HSN)"),
    "stationery": ("4820", "12%", "Goods (HSN)"),
    "electronics": ("8517", "18%", "Goods (HSN)"),
    "transport": ("9965", "5% (GTA without ITC) / 12% (with ITC)", "Service (SAC)"),
    "freight": ("9965", "5% / 12%", "Service (SAC)"),
    "consulting": ("9983", "18%", "Service (SAC)"),
    "software": ("998314", "18%", "Service (SAC)"),
    "rent": ("9972", "18% (commercial)", "Service (SAC)"),
    "restaurant": ("9963", "5% (without ITC)", "Service (SAC)"),
}


def handle_hsn_sac_query(question, hindi):
    """Look up Indian GST HSN/SAC codes and typical slabs."""
    m = re.search(r"(?:hsn|sac)\s*(?:code)?\s*(?:for|of|ka|ki|के\s*लिए)?\s+([a-zA-Z\s]+)|([a-zA-Z]+)\s+(?:ka|ki)?\s*(?:hsn|sac)\s*(?:code)?", question, re.I)
    if not m:
        return None
    term = (m.group(1) or m.group(2) or "").strip().lower()
    for key, (code, rate, kind) in HSN_SAC_TABLE.items():
        if key in term or term in key:
            msg = (
                f"{key.title()} ({kind}): कोड {code}, सामान्य GST दर {rate}।"
                if hindi
                else f"{key.title()} — {kind} Code: {code}, typical GST slab: {rate}."
            )
            return Response({"agent": "GST & Tax Agent", "answer": msg})
    return Response({
        "agent": "GST & Tax Agent",
        "answer": f"'{term}' के लिए सटीक HSN/SAC कोड नहीं मिला। प्रमुख वस्तुएं: चावल (1006), आटा (1101), चाय (0902), चीनी (1701), साबुन (3401), परिवहन SAC (9965)।"
        if hindi
        else f"No exact HSN/SAC match for '{term}'. Common codes: Rice (1006), Atta (1101), Tea (0902), Sugar (1701), Soap (3401), Transport SAC (9965).",
    })


def handle_leave_command(business, role, question, hindi):
    """Mark an employee on leave or present/absent today via voice."""
    m = re.fullmatch(
        r"(?:mark|set|record)?\s*(.+?)\s+(?:as\s+|on\s+)?(leave|absent|present|छुट्टी)\s*(?:today|आज)?",
        question, re.I,
    )
    if not m:
        return None
    target = m.group(1).strip()
    if target.lower() in {"show", "list", "check", "my", "all", "attendance"}:
        return None
    require(role, FINANCE)
    emp = Employee.objects.filter(business=business, name__iexact=target).first() or Employee.objects.filter(business=business, name__icontains=target).first()
    if not emp:
        return Response({"agent": "Payroll Agent", "clarification": f"कर्मचारी '{target}' नहीं मिला।" if hindi else f"Employee '{target}' not found."})
    raw_status = m.group(2).lower()
    status = "leave" if raw_status in {"leave", "छुट्टी"} else raw_status
    today = timezone.localdate()
    Attendance.objects.update_or_create(employee=emp, date=today, defaults={"status": status})
    return Response({
        "agent": "Payroll Agent",
        "created": "attendance",
        "navigate": "Operations",
        "answer": f"{emp.name} की आज ({today}) की उपस्थिति '{status}' दर्ज की गई।" if hindi else f"Marked {emp.name} as {status} for {today}. Opening Operations.",
    })


def handle_employees_query(business, role, question, hindi):
    """Answer queries like 'where can I see my employees' or 'show employees'."""
    if not re.search(r"\b(?:employee|employees|staff|worker|workers|team)\b|कर्मचारी|स्टाफ", question, re.I):
        return None
    if re.search(r"\b(?:add|create|new|hire|delete|remove)\b|नया|जोड़ो|जोड़ें|हटाओ", question, re.I):
        return None
    require(role, FINANCE)
    emps = list(Employee.objects.filter(business=business).order_by("name").values("name", "code", "basic_pay"))
    currency = getattr(getattr(business, "setup", None), "currency", "INR") or "INR"
    if not emps:
        msg = "अभी कोई कर्मचारी दर्ज नहीं है। Operations टैब में जाकर या 'add employee' कहकर जोड़ें।" if hindi else "No employees added yet. Opening Operations so you can add staff, or say 'add an employee'."
    else:
        summary = ", ".join(f"{e['name']} ({e['code']}, {currency} {e['basic_pay']})" for e in emps[:8])
        msg = f"कर्मचारी ({len(emps)}): {summary}। Operations खोल रहे हैं।" if hindi else f"You have {len(emps)} employee(s): {summary}. Opening Operations."
    return Response({"navigate": "Operations", "answer": msg})


def handle_pending_action(business, role, text, pending, hindi):
    """Continue multi-turn slot-filling for add_employee or add_product."""
    action_type = pending.get("type")
    step = pending.get("step")
    data = dict(pending.get("data") or {})
    clean = text.strip().rstrip(".!।")
    if clean.lower() in {"cancel", "stop", "nevermind", "radd", "रद्द", "रद्द करो"}:
        return Response({"answer": "रद्द किया गया।" if hindi else "Cancelled.", "pending_action": None})

    if action_type == "add_employee":
        require(role, FINANCE)
        if step == "name":
            name = re.sub(r"^(?:his|her|their|the)?\s*name\s+is\s+", "", clean, flags=re.I).strip()
            if not name:
                return Response({"answer": "कृपया कर्मचारी का नाम बताएं।" if hindi else "Please tell me the employee's name.", "pending_action": pending})
            data["name"] = name.title()
            return Response({
                "answer": f"ठीक है, {data['name']}। अब उनका मासिक मूल वेतन (salary) और वैकल्पिक कोड बताएं (जैसे 'salary 15000' या 'code E2 salary 15000')।" if hindi else f"Got it, {data['name']}. What is their monthly basic salary and optional employee code? (e.g. '15000' or 'code E2 salary 15000')",
                "pending_action": {"type": "add_employee", "step": "details", "data": data},
            })
        if step == "details":
            code_m = re.search(r"\b(?:code|कोड)\s+([A-Za-z0-9_-]+)", clean, re.I)
            pay_m = re.search(r"₹?\s*(\d+(?:\.\d{1,2})?)", clean)
            if not pay_m:
                return Response({"answer": "कृपया वेतन की राशि बताएं (जैसे '15000')।" if hindi else "Please provide the basic salary amount (e.g. '15000').", "pending_action": pending})
            pay = money(Decimal(pay_m.group(1)))
            code = code_m.group(1).upper() if code_m else ""
            if not code:
                idx = Employee.objects.filter(business=business).count() + 1
                code = f"EMP{idx}"
                while Employee.objects.filter(business=business, code=code).exists():
                    idx += 1
                    code = f"EMP{idx}"
            elif Employee.objects.filter(business=business, code=code).exists():
                return Response({"answer": f"Code {code} already exists. Please choose another code and salary.", "pending_action": pending})
            Employee.objects.create(business=business, name=data["name"], code=code, basic_pay=pay)
            return Response({
                "created": "employee",
                "navigate": "Operations",
                "pending_action": None,
                "answer": f"कर्मचारी '{data['name']}' (कोड: {code}, वेतन: {pay}) जोड़ दिया गया है।" if hindi else f"Employee '{data['name']}' (Code: {code}, Basic Pay: {pay}) added! Opening Operations.",
            })

    if action_type == "add_product":
        require(role, STOCK_ROLE)
        if step == "name":
            name = re.sub(r"^(?:the)?\s*(?:product|item)?\s*name\s+is\s+", "", clean, flags=re.I).strip()
            if not name:
                return Response({"answer": "कृपया उत्पाद का नाम बताएं।" if hindi else "Please tell me the product name.", "pending_action": pending})
            data["name"] = name.title()
            return Response({
                "answer": f"ठीक है, {data['name']}। यह किस इकाई (unit) में बिकता है? (जैसे kg, piece, packet, litre — या एक साथ 'SKU ATTA1 unit kg reorder 10' कहें)" if hindi else f"Got it, {data['name']}. What unit is it sold in? (e.g. kg, piece, packet, litre — or give all details like 'SKU ATTA1 unit kg reorder 10')",
                "pending_action": {"type": "add_product", "step": "details", "data": data},
            })
        if step == "details":
            sku_m = re.search(r"\bSKU\s+([A-Za-z0-9_-]+)", clean, re.I)
            unit_m = re.search(r"\b(?:unit|इकाई)\s+([A-Za-z]+)", clean, re.I)
            re_m = re.search(r"\b(?:reorder|रीऑर्डर)\s+(\d+(?:\.\d{1,3})?)", clean, re.I)
            if unit_m:
                data["unit"] = unit_m.group(1).lower()
            elif not sku_m and not re_m:
                unit_only = re.fullmatch(r"(?:in\s+|by\s+|unit\s+)?([A-Za-z]+)", clean, re.I)
                if unit_only and unit_only.group(1).lower() not in {"skip", "auto", "none"}:
                    data["unit"] = unit_only.group(1).lower()
            if sku_m:
                sku_val = sku_m.group(1).upper()
                if Product.objects.filter(business=business, sku=sku_val).exists():
                    return Response({
                        "answer": f"SKU {sku_val} पहले से मौजूद है। कृपया कोई अन्य SKU बताएं।" if hindi else f"SKU {sku_val} already exists. Please choose a different SKU.",
                        "pending_action": {"type": "add_product", "step": "sku", "data": data},
                    })
                data["sku"] = sku_val
            if re_m:
                data["reorder_level"] = re_m.group(1)

            if not data.get("unit"):
                return Response({
                    "answer": f"कृपया {data['name']} की इकाई (unit) बताएं (जैसे kg, piece, packet, litre)।" if hindi else f"Please tell me the unit for {data['name']} (e.g. kg, piece, packet, litre).",
                    "pending_action": {"type": "add_product", "step": "details", "data": data},
                })
            if not data.get("sku"):
                return Response({
                    "answer": f"इकाई {data['unit']} सेट हो गई। {data['name']} का SKU कोड क्या रखें? (जैसे 'ATTA01', या अपने आप बनाने के लिए 'auto' कहें)" if hindi else f"Unit set to {data['unit']}. What SKU code should I use for {data['name']}? (e.g. 'ATTA01', or say 'auto' to generate one)",
                    "pending_action": {"type": "add_product", "step": "sku", "data": data},
                })
            if "reorder_level" not in data:
                return Response({
                    "answer": f"SKU {data['sku']} सेट हो गया। रीऑर्डर स्तर (न्यूनतम स्टॉक अलर्ट) क्या रखें? (जैसे '10' या '0')" if hindi else f"SKU set to {data['sku']}. What is the reorder level (minimum stock alert)? (e.g. '10' or '0')",
                    "pending_action": {"type": "add_product", "step": "reorder", "data": data},
                })
            reorder = Decimal(str(data["reorder_level"]))
            Product.objects.create(business=business, name=data["name"], sku=data["sku"], unit=data["unit"], reorder_level=reorder)
            return Response({
                "created": "product",
                "navigate": "Stock",
                "pending_action": None,
                "answer": f"उत्पाद '{data['name']}' (SKU: {data['sku']}, Unit: {data['unit']}, Reorder: {reorder}) स्टॉक में जोड़ दिया गया है।" if hindi else f"Product '{data['name']}' (SKU: {data['sku']}, Unit: {data['unit']}, Reorder: {reorder}) added to Stock!",
            })
        if step == "sku":
            if clean.lower() in {"auto", "skip", "default", "अपने आप", "कोई भी"}:
                base = (re.sub(r"[^A-Za-z0-9]", "", data["name"])[:8] or "ITEM").upper()
                sku = base
                idx = 2
                while Product.objects.filter(business=business, sku=sku).exists():
                    sku = f"{base[:6]}{idx}"
                    idx += 1
            else:
                raw_sku = re.sub(r"^(?:the\s+)?sku\s*(?:code\s*)?(?:is|:)?\s*", "", clean, flags=re.I).strip()
                sku_m = re.fullmatch(r"([A-Za-z0-9_-]+)", raw_sku)
                if not sku_m:
                    return Response({
                        "answer": "कृपया मान्य SKU कोड बताएं (अक्षर या अंक, जैसे 'ATTA01') या 'auto' कहें।" if hindi else "Please provide a valid SKU code (letters/numbers like 'ATTA01'), or say 'auto'.",
                        "pending_action": pending,
                    })
                sku = sku_m.group(1).upper()
                if Product.objects.filter(business=business, sku=sku).exists():
                    return Response({
                        "answer": f"SKU {sku} पहले से मौजूद है। कृपया कोई अन्य SKU बताएं।" if hindi else f"SKU {sku} already exists. Please choose a different SKU.",
                        "pending_action": pending,
                    })
            data["sku"] = sku
            if "reorder_level" not in data:
                return Response({
                    "answer": f"SKU {sku} सेट हो गया। रीऑर्डर स्तर (न्यूनतम स्टॉक अलर्ट) क्या रखें? (जैसे '10' या '0')" if hindi else f"SKU set to {sku}. What is the reorder level (minimum stock alert)? (e.g. '10' or '0')",
                    "pending_action": {"type": "add_product", "step": "reorder", "data": data},
                })
            reorder = Decimal(str(data["reorder_level"]))
            Product.objects.create(business=business, name=data["name"], sku=data["sku"], unit=data["unit"], reorder_level=reorder)
            return Response({
                "created": "product",
                "navigate": "Stock",
                "pending_action": None,
                "answer": f"उत्पाद '{data['name']}' (SKU: {data['sku']}, Unit: {data['unit']}, Reorder: {reorder}) स्टॉक में जोड़ दिया गया है।" if hindi else f"Product '{data['name']}' (SKU: {data['sku']}, Unit: {data['unit']}, Reorder: {reorder}) added to Stock!",
            })
        if step == "reorder":
            if clean.lower() in {"none", "no", "zero", "skip", "नहीं", "शून्य"}:
                reorder = Decimal("0")
            else:
                num_m = re.search(r"(\d+(?:\.\d{1,3})?)", clean)
                if not num_m:
                    return Response({
                        "answer": "कृपया रीऑर्डर स्तर के लिए एक संख्या बताएं (जैसे '10' या '0')।" if hindi else "Please enter a number for the reorder level (e.g. '10' or '0').",
                        "pending_action": pending,
                    })
                reorder = Decimal(num_m.group(1))
            if Product.objects.filter(business=business, sku=data["sku"]).exists():
                return Response({
                    "answer": f"SKU {data['sku']} पहले से मौजूद है। कृपया कोई अन्य SKU बताएं।" if hindi else f"SKU {data['sku']} already exists. Please choose a different SKU.",
                    "pending_action": {"type": "add_product", "step": "sku", "data": {k: v for k, v in data.items() if k != "sku"}},
                })
            Product.objects.create(business=business, name=data["name"], sku=data["sku"], unit=data["unit"], reorder_level=reorder)
            return Response({
                "created": "product",
                "navigate": "Stock",
                "pending_action": None,
                "answer": f"उत्पाद '{data['name']}' (SKU: {data['sku']}, Unit: {data['unit']}, Reorder: {reorder}) स्टॉक में जोड़ दिया गया है।" if hindi else f"Product '{data['name']}' (SKU: {data['sku']}, Unit: {data['unit']}, Reorder: {reorder}) added to Stock!",
            })
    return None


def handle_incomplete_intent(question, hindi):
    """Start interactive slot-filling when user wants to add an item or employee without details."""
    q = question.lower()
    if re.search(r"\b(?:list|add|create|new)\b.*\b(?:item|product)\b|\b(?:another|new)\s+(?:item|product)\b", q) and not re.search(r"\b(?:sku|unit|reorder)\b", q):
        if re.fullmatch(r".*(?:want\s+to|need\s+to|how\s+to|please|can\s+i|i'd\s+like\s+to)?\s*(?:list|add|create)\s+(?:(?:an?|another|new)\s+)*(?:item|product).*", q):
            return Response({
                "answer": "ज़रूर! नए उत्पाद का नाम क्या है?" if hindi else "Sure! What is the name of the product you want to add?",
                "pending_action": {"type": "add_product", "step": "name", "data": {}},
            })
    if re.fullmatch(r".*(?:want\s+to|need\s+to|how\s+to|please|can\s+i|i'd\s+like\s+to)?\s*(?:add|hire|create)\s+(?:(?:an?|another|new)\s+)*(?:employee|staff|worker).*", q):
        return Response({
            "answer": "ज़रूर! नए कर्मचारी का नाम क्या है?" if hindi else "Sure! What is the new employee's name?",
            "pending_action": {"type": "add_employee", "step": "name", "data": {}},
        })
    return None


def handle_add_contact_command(business, role, question, hindi):
    """Create a contact via voice: 'add customer Rahul phone 9876543210'."""
    match = re.fullmatch(
        r"(?:add|create|new|नया|जोड़ो|जोड़ें)\s+(customer|supplier|ग्राहक|सप्लायर|आपूर्तिकर्ता)\s+(.+?)(?:\s+(?:phone|फोन|mobile|मोबाइल|number)\s+([\d\s+\-]+))?(?:\s+(?:address|पता)\s+(.+))?",
        question, re.I,
    )
    if not match:
        return None
    require(role, TRADING)
    kind_raw = match[1].strip().lower()
    kind = "supplier" if kind_raw in {"supplier", "सप्लायर", "आपूर्तिकर्ता"} else "customer"
    name = match[2].strip()
    phone = (match[3] or "").strip()
    address = (match[4] or "").strip()
    if Contact.objects.filter(business=business, kind=kind, name__iexact=name).exists():
        return Response({"clarification": f"{name} पहले से संपर्क में है।" if hindi else f"{name} already exists in contacts."})
    Contact.objects.create(business=business, kind=kind, name=name, phone=phone, address=address)
    label = ("ग्राहक" if kind == "customer" else "सप्लायर") if hindi else kind.title()
    return Response({"created": "contact", "answer": f"{label} '{name}' जोड़ा गया।" if hindi else f"{kind.title()} '{name}' added successfully."})


def handle_expense_command(business, role, question, hindi):
    """Return an expense proposal: 'expense 500 for electricity'."""
    match = re.fullmatch(
        rf"(?:expense|kharcha|खर्चा|खर्च|spend|spent|kharach)\s+₹?\s*(\d+(?:\.\d{{1,2}})?)\s*{RUPEE_WORDS}?\s*(?:for|on|ke\s+liye|ka|ki|की|के\s+लिए|par|पर)?\s*(.+)",
        question, re.I,
    )
    if not match:
        match = re.fullmatch(
            rf"(.+?)\s+(?:ka|ki|ke\s+liye|का|की|के\s+लिए)\s+₹?\s*(\d+(?:\.\d{{1,2}})?)\s*{RUPEE_WORDS}?\s+(?:kharcha|खर्चा|खर्च|expense)",
            question, re.I,
        )
        if match:
            memo, amount_str = match[1].strip(), match[2]
        else:
            return None
    else:
        amount_str, memo = match[1], match[2].strip()
    require(role, FINANCE)
    try:
        amount = money(Decimal(amount_str))
    except (InvalidOperation, ValueError):
        return None
    if amount <= 0:
        return Response({"clarification": "खर्चे की राशि 0 से अधिक होनी चाहिए।" if hindi else "Expense amount must be positive."})
    setup = getattr(business, "setup", None)
    if not setup:
        return Response({"clarification": "पहले व्यवसाय सेटअप पूरा करें।" if hindi else "Complete business setup first."})
    payload = {
        "kind": "expense",
        "settlement": "cash",
        "amount": format(amount, "f"),
        "request_id": str(uuid4()),
        "memo": re.sub(r"[.!।]+$", "", memo).strip() or "Voice expense",
    }
    return Response({"proposal": payload})


def handle_purchase_command(business, role, question, hindi):
    """Return a purchase proposal: 'purchase 50 rice from Peepal at 60'."""
    match = re.fullmatch(
        rf"(?:purchase|buy|kharido|खरीदो|खरीदें|mangwao|मंगवाओ)\s+(\d+(?:\.\d{{1,3}})?)\s+(?:{UNITS}\s+)?(.+?)\s+(?:from|se|से)\s+(.+?)\s+(?:at|@|(?:for|mein|me|में)\s*)?₹?\s*(\d+(?:\.\d{{1,2}})?)\s*{RUPEE_WORDS}?",
        question, re.I,
    )
    if not match:
        return None
    require(role, FINANCE)
    qty, product_name, supplier_name, price = match[1], canonical_product_name(match[2]), match[3].strip(), match[4]
    products = Product.objects.filter(business=business)
    prod_matches = list(products.filter(Q(sku__iexact=product_name) | Q(name__iexact=product_name)).values_list("pk", flat=True)[:2])
    if not prod_matches:
        prod_matches = list(products.filter(name__icontains=product_name).values_list("pk", flat=True)[:2])
    if len(prod_matches) != 1:
        return Response({"clarification": "उत्पाद नहीं मिला। सही SKU या नाम लिखें।" if hindi else "Product not found. Use the correct SKU or name."})
    suppliers = Contact.objects.filter(business=business, kind="supplier")
    supp_matches = list(suppliers.filter(name__iexact=supplier_name)[:2]) or list(suppliers.filter(name__icontains=supplier_name)[:2])
    if len(supp_matches) != 1:
        return Response({"clarification": "सप्लायर नहीं मिला।" if hindi else f"Supplier '{supplier_name}' not found in contacts."})
    payload = {
        "kind": "purchase",
        "settlement": "credit",
        "contact": supp_matches[0].pk,
        "request_id": str(uuid4()),
        "memo": f"Voice purchase from {supp_matches[0].name}",
        "lines": [{"product": prod_matches[0], "quantity": qty, "unit_price": price}],
    }
    return Response({"proposal": payload})


def handle_outstanding_query(business, role, hindi):
    """Summarise outstanding receivables."""
    require(role, TRADING)
    setup = getattr(business, "setup", None)
    cur = setup.currency if setup else "INR"
    receivable_rows = (
        Posting.objects.filter(entry__business=business, account="receivables")
        .values("entry__contact__name")
        .annotate(total=Sum("amount"))
        .exclude(total=ZERO)
        .order_by("-total")[:10]
    )
    items = [(r["entry__contact__name"] or "Walk-in", r["total"]) for r in receivable_rows if r["total"] and r["total"] > 0]
    if not items:
        return Response({"answer": "कोई बकाया उधार नहीं है।" if hindi else "No outstanding receivables."})
    total = sum(amt for _, amt in items)
    details = ", ".join(f"{name} {cur} {money(amt):.2f}" for name, amt in items[:5])
    suffix = (f" और {len(items) - 5} अन्य।" if hindi else f" and {len(items) - 5} more.") if len(items) > 5 else ""
    if hindi:
        return Response({"answer": f"कुल बकाया उधार {cur} {money(total):.2f}। {details}।{suffix}"})
    return Response({"answer": f"Total outstanding receivables {cur} {money(total):.2f}. {details}.{suffix}"})


def handle_profit_query(business, role, hindi):
    """Summarise profit and loss from ledger postings."""
    require(role, FINANCE)
    setup = getattr(business, "setup", None)
    if not setup:
        return Response({"clarification": "पहले व्यवसाय सेटअप पूरा करें।" if hindi else "Complete business setup first."})
    cur = setup.currency
    postings = Posting.objects.filter(entry__business=business)
    sales = -(postings.filter(account="sales").aggregate(net=Sum("amount"))["net"] or ZERO)
    cost = postings.filter(account="cost of sales").aggregate(net=Sum("amount"))["net"] or ZERO
    expenses = postings.filter(account="expenses").aggregate(net=Sum("amount"))["net"] or ZERO
    gross = sales - cost
    net = gross - expenses
    if hindi:
        return Response({"answer": (
            f"कुल बिक्री {cur} {money(sales):.2f}, "
            f"सकल लाभ {cur} {money(gross):.2f}, "
            f"खर्चे {cur} {money(expenses):.2f}, "
            f"शुद्ध लाभ {cur} {money(net):.2f}।"
        )})
    return Response({"answer": (
        f"Total sales {cur} {money(sales):.2f}, "
        f"gross profit {cur} {money(gross):.2f}, "
        f"expenses {cur} {money(expenses):.2f}, "
        f"net profit {cur} {money(net):.2f}."
    )})


GOVT_SCHEMES = [
    {"name": "PM SVANidhi", "hindi": "पीएम स्वनिधि", "desc": "Collateral-free ₹10K–50K working capital for street vendors"},
    {"name": "PMEGP", "hindi": "पीएमईजीपी", "desc": "Up to ₹50 lakh for new micro enterprises"},
    {"name": "Udyam Registration", "hindi": "उद्यम पंजीकरण", "desc": "Free MSME registration for subsidies and priority lending"},
    {"name": "MUDRA Yojana", "hindi": "मुद्रा योजना", "desc": "₹50K–10L collateral-free loans for small businesses"},
    {"name": "Stand-Up India", "hindi": "स्टैंड-अप इंडिया", "desc": "₹10L–1Cr bank loans for SC/ST/women entrepreneurs"},
    {"name": "CGTMSE", "hindi": "सीजीटीएमएसई", "desc": "Credit guarantee up to ₹5Cr for collateral-free MSME loans"},
    {"name": "GeM Portal", "hindi": "GeM पोर्टल", "desc": "Sell products/services to government buyers online"},
]


def handle_emi_or_udyam_query(question, hindi):
    """Calculate loan EMI or return Udyam registration & MSME loan eligibility guidance."""
    if re.search(r"\budyam\b|उद्यम|\bloan\s+eligibility\b|\bmsme\s+loan\b", question, re.I):
        if hindi:
            msg = (
                "उद्यम पंजीकरण (Udyam Registration) गाइड:\n"
                "1) आधिकारिक पोर्टल udyamregistration.gov.in पर जाएं (यह 100% मुफ्त है)।\n"
                "2) आधार नंबर, पैन (PAN) और बैंक खाता विवरण दर्ज करें।\n"
                "3) सूक्ष्म (Micro) श्रेणी: ₹1 करोड़ तक निवेश और ₹5 करोड़ तक टर्नओवर।\n"
                "4) लाभ: MUDRA (₹50K–₹10L बिना गारंटी लोन), CGTMSE क्रेडिट गारंटी, और प्राथमिकता ऋण।"
            )
        else:
            msg = (
                "Udyam Registration & MSME Loan Eligibility Guide:\n"
                "1) Register free on the official portal udyamregistration.gov.in (zero government fee).\n"
                "2) Keep Aadhaar, PAN, and business bank account details ready (GSTIN if applicable).\n"
                "3) Micro Enterprise limit: up to ₹1 Cr investment and ₹5 Cr annual turnover.\n"
                "4) Unlocks MUDRA loans (₹50K–₹10L collateral-free), CGTMSE credit guarantee, and priority sector lending."
            )
        return Response({"agent": "Growth & Compliance Agent", "answer": msg})

    emi_match = re.search(
        r"\bemi\b.*?(\d+(?:\.\d+)?)\s*(?:at|@|rate)?\s*(\d+(?:\.\d+)?)\s*%?(?:\s*(?:percent|interest))?\s*(?:for|in)?\s*(\d+)\s*(months?|years?|yrs?)?",
        question, re.I,
    )
    if emi_match:
        principal = Decimal(emi_match.group(1))
        annual_rate = Decimal(emi_match.group(2))
        tenure = int(emi_match.group(3))
        unit = (emi_match.group(4) or "months").lower()
        months = tenure * 12 if unit.startswith(("year", "yr")) else tenure
        if principal <= 0 or annual_rate < 0 or months <= 0 or months > 600:
            return Response({"agent": "Finance Agent", "clarification": "Enter valid loan amount, interest rate, and tenure (1–600 months)."})
        if annual_rate == 0:
            emi = money(principal / Decimal(months))
        else:
            r = float(annual_rate) / 1200.0
            factor = (1.0 + r) ** months
            emi_float = float(principal) * r * factor / (factor - 1.0)
            emi = money(Decimal(str(emi_float)))
        total_payable = money(emi * Decimal(months))
        total_interest = money(total_payable - principal)
        msg = (
            f"ऋण ₹{money(principal):,.2f} ({annual_rate}% वार्षिक, {months} महीने): मासिक EMI ₹{emi:,.2f}, कुल ब्याज ₹{total_interest:,.2f}, कुल भुगतान ₹{total_payable:,.2f}।"
            if hindi
            else f"Loan ₹{money(principal):,.2f} at {annual_rate}% p.a. for {months} months: Monthly EMI ₹{emi:,.2f} · Total Interest ₹{total_interest:,.2f} · Total Payable ₹{total_payable:,.2f}."
        )
        return Response({"agent": "Finance Agent", "answer": msg})

    if re.fullmatch(r"(?:emi|emi\s+calculator|loan\s+emi|calculate\s+emi)", question, re.I):
        return Response({
            "agent": "Finance Agent",
            "answer": "EMI की गणना के लिए कहें: 'EMI 500000 at 12% for 24 months'।" if hindi else "To calculate EMI, say for example: 'EMI 500000 at 12% for 24 months'.",
        })
    return None


def handle_advice_or_schemes(business, question, hindi):
    """Return government scheme info or business advice."""
    if re.fullmatch(
        r"(?:government\s+schemes?|sarkari\s+yojana|govt?\s+schemes?|सरकारी\s+योजना|yojana|योजना|schemes?|subsidy|सब्सिडी|MSME\s+schemes?|loan\s+schemes?|yojnaen|योजनाएं)",
        question, re.I,
    ):
        lines = [f"• {s['hindi'] if hindi else s['name']} – {s['desc']}" for s in GOVT_SCHEMES]
        header = "व्यवसाय के लिए सरकारी योजनाएं:" if hindi else "Government schemes for businesses:"
        return Response({"answer": header + "\n" + "\n".join(lines)})
    if re.fullmatch(
        r"(?:(?:how\s+(?:to|can\s+I)\s+)?grow\s+(?:my\s+)?business|business\s+(?:advice|tips?|suggestion|growth|strategy)|kaise\s+badhaye|advice\s+do|sujhav\s+do|tips?\s+(?:do|dena|dijiye)|business\s+kaise\s+badhaye|व्यापार\s+कैसे\s+बढ़ाए|सुझाव\s+दो|सलाह\s+दो|help\s+me\s+grow|growth\s+tips?|mera\s+business\s+kaise\s+badhega)",
        question, re.I,
    ):
        key = os.getenv("GEMINI_API_KEY", "").strip()
        if key:
            from .cloud import gemini
            info = daily_briefing_summary(business)
            restock, low_items = stock_reorder_summary(business, timezone.localdate())
            setup = getattr(business, "setup", None)
            cur = setup.currency if setup else "INR"
            prompt = (
                "You are an expert Indian MSME business advisor. Give 3-5 specific, actionable growth tips "
                "based on these figures. Be concise and practical. "
                + ("Reply in Hindi." if hindi else "Reply in English.") + "\n"
                + f"Currency: {cur}\n"
                + json.dumps({"today": info, "low_stock": low_items, "restock": restock}, default=str)
            )
            try:
                return Response({"answer": gemini([{"text": prompt}], key)})
            except Exception:
                pass
        if hindi:
            return Response({"answer": (
                "व्यापार बढ़ाने के सुझाव:\n"
                "• सबसे ज्यादा बिकने वाले उत्पाद पर ध्यान दें\n"
                "• UPI/डिजिटल पेमेंट अपनाएं\n"
                "• कम स्टॉक वाले उत्पाद समय पर रीऑर्डर करें\n"
                "• उधार की नियमित वसूली करें\n"
                "• Udyam Registration करवाएं (मुफ्त)\n"
                "• MUDRA योजना से बिना गारंटी लोन लें"
            )})
        return Response({"answer": (
            "Business growth tips:\n"
            "• Focus on best-selling products and stock them adequately\n"
            "• Accept UPI/digital payments for customer convenience\n"
            "• Reorder low-stock items before they run out\n"
            "• Follow up on overdue credit (udhaar) regularly\n"
            "• Register on Udyam (free MSME registration) for government benefits\n"
            "• Explore MUDRA loans (₹50K–₹10L collateral-free) for expansion"
        )})
    return None


def handle_receipt_command(business, role, question, hindi):
    """Return a receipt proposal: 'receipt 1000 from Rahul'."""
    match = re.fullmatch(
        rf"(?:receipt|received|got|collected|vasool|vasuli|वसूली|payment\s+received|paisa\s+aaya|paisa\s+mila)\s+(?:of\s+)?₹?\s*(?:{RUPEE_WORDS}\s+)?(\d+(?:\.\d{{1,2}})?)\s*{RUPEE_WORDS}?\s+(?:from|se|से)\s+(.+?)(?:\s+back)?",
        question, re.I,
    )
    if not match:
        match = re.fullmatch(
            rf"(.+?)\s+(?:se|से)\s+₹?\s*(?:{RUPEE_WORDS}\s+)?(\d+(?:\.\d{{1,2}})?)\s*{RUPEE_WORDS}?\s+(?:vasool|vasuli|receipt|received|mila|मिला|aaya|आया|li)(?:\s+(?:kiya|karo|किया|करो|ki|की))?",
            question, re.I,
        )
        if not match:
            match = re.fullmatch(
                rf"(.+?)\s+(?:has\s+|have\s+)?(?:given|gave|paid|returned|sent)\s+(?:me\s+|us\s+)?(?:₹|{RUPEE_WORDS})?\s*(\d+(?:\.\d{{1,2}})?)\s*{RUPEE_WORDS}?(?:\s+back)?",
                question, re.I,
            )
        if not match:
            return None
        customer_name, amount_str = match[1].strip(), match[2]
    else:
        amount_str, customer_name = match[1], match[2].strip()
    require(role, TRADING)
    try:
        amount = money(Decimal(amount_str))
    except (InvalidOperation, ValueError):
        return None
    if amount <= 0:
        return None
    customer, error = resolve_customer(business, customer_name)
    if error:
        return Response({"clarification": error})
    if customer is None:
        return Response({"clarification": f"ग्राहक '{customer_name}' नहीं मिला।" if hindi else f"Customer '{customer_name}' not found."})
    sales = Entry.objects.filter(business=business, kind="sale", contact=customer).order_by("pk")
    for sale in sales:
        due = Posting.objects.filter(
            Q(entry=sale) | Q(entry__reference=sale), account="receivables"
        ).aggregate(net=Sum("amount"))["net"] or ZERO
        if due > 0:
            receipt_amount = min(amount, due)
            payload = {
                "kind": "receipt",
                "settlement": "cash",
                "amount": format(receipt_amount, "f"),
                "reference": sale.pk,
                "request_id": str(uuid4()),
                "memo": f"Receipt from {customer.name}",
            }
            return Response({"proposal": payload,
                             "answer": f"₹{receipt_amount:.2f} {'वसूली' if hindi else 'receipt'} — {sale.invoice_number or '#' + str(sale.pk)}"})
    return Response({"clarification": f"{customer.name} का कोई बकाया नहीं है।" if hindi else f"No outstanding dues for {customer.name}."})


def execute_gemini_intent(business, role, text, language, previous, credit_ctx, hindi):
    from .cloud import gemini_interpret_voice

    products = list(Product.objects.filter(business=business).values("name", "sku", "unit"))
    customers = list(Contact.objects.filter(business=business, kind="customer").values_list("name", flat=True))
    data = gemini_interpret_voice(text, products, customers, language, previous, credit_ctx)
    intent = str(data.get("intent") or "").lower()

    if intent == "stock_query" and data.get("product_name"):
        return stock_query_response(business, canonical_product_name(str(data["product_name"])), hindi)
    if intent == "cash_balance":
        return cash_or_sales_response(business, role, "cash", hindi)
    if intent == "sales_today":
        return cash_or_sales_response(business, role, "sales", hindi)
    if intent == "customer_balance" and data.get("customer_name"):
        return customer_balance_response(business, str(data["customer_name"]), hindi)
    if intent == "tax_check":
        return gst_check_response(business, role, hindi)
    if intent == "income_tax" and data.get("income"):
        return income_tax_response(business, role, data["income"], False, hindi)
    if intent == "stock_reorder":
        return reorder_response(business, hindi)
    if intent == "daily_briefing":
        require(role, FINANCE)
        if not getattr(business, "setup", None):
            return Response({"clarification": "पहले व्यवसाय सेटअप पूरा करें।" if hindi else "Complete business setup first."})
        return Response({"answer": format_briefing(business, hindi)})
    if intent == "credit_sale" and data.get("customer_name"):
        cust_name = str(data["customer_name"]).strip()
        if data.get("product_name") and data.get("quantity") and data.get("price"):
            customer, error = resolve_customer(business, cust_name)
            if error:
                return Response({"clarification": error})
            prod = canonical_product_name(str(data["product_name"]))
            state = {
                "business_id": business.pk,
                "text": f"sell {data['quantity']} {prod} at {data['price']}",
                "hindi": hindi,
                "settlement": "credit",
                "contact_id": customer.pk if customer else None,
                "contact_name": customer.name if customer else cust_name.title(),
                "new_customer": "" if customer else cust_name.title(),
            }
            res = sale_graph().invoke(state)
            terms = {k: res[k] for k in ("product_name", "quantity", "price", "contact_id", "contact_name", "new_customer", "settlement") if k in res}
            if res.get("clarification"):
                return Response({"clarification": res["clarification"], "terms": terms})
            return Response({"proposal": res["proposal"], "terms": terms})
        if data.get("amount"):
            resp = build_credit_draft_response(business, cust_name, data["amount"], hindi)
            if resp is not None:
                return resp
    if intent == "sale" and data.get("product_name") and data.get("quantity") and data.get("price"):
        prod = canonical_product_name(str(data["product_name"]))
        res = sale_graph().invoke({
            "business_id": business.pk,
            "text": f"sell {data['quantity']} {prod} at {data['price']}",
            "hindi": hindi,
            "previous": previous,
        })
        terms = {k: res[k] for k in ("product_name", "quantity", "price") if k in res}
        if res.get("clarification"):
            return Response({"clarification": res["clarification"], "terms": terms})
        proposal = res["proposal"]
        rate = str(data.get("gst_rate") or "0")
        treatment = str(data.get("tax_treatment") or "none").lower()
        if treatment in {"intrastate", "interstate", "ut"} and Decimal(rate) > 0:
            proposal["tax_treatment"] = treatment
            for line in proposal["lines"]:
                line["gst_rate"] = rate
        return Response({"proposal": proposal, "terms": terms})
    if intent == "navigate" and data.get("tab"):
        tab = TAB_MAP.get(str(data["tab"]).lower())
        if tab:
            return Response({"navigate": tab, "answer": f"{tab} खोल रहे हैं।" if hindi else f"Opening {tab}."})
    if intent == "add_product":
        name = str(data.get("name") or "").strip()
        if not name:
            return Response({
                "answer": "ज़रूर! नए उत्पाद का नाम क्या है?" if hindi else "Sure! What is the name of the product you want to add?",
                "pending_action": {"type": "add_product", "step": "name", "data": {}},
            })
        sku = str(data.get("sku") or "").strip().upper()
        unit = str(data.get("unit") or "").strip().lower()
        reorder_raw = str(data.get("reorder_level") or "").strip()
        if not unit or not sku or not reorder_raw:
            p_data = {"name": name.title()}
            if unit:
                p_data["unit"] = unit
            if sku:
                p_data["sku"] = sku
            if reorder_raw:
                p_data["reorder_level"] = reorder_raw
            if not unit:
                return Response({
                    "answer": f"ठीक है, {p_data['name']}। यह किस इकाई (unit) में बिकता है? (जैसे kg, piece, packet, litre)" if hindi else f"Got it, {p_data['name']}. What unit is it sold in? (e.g. kg, piece, packet, litre)",
                    "pending_action": {"type": "add_product", "step": "details", "data": p_data},
                })
            if not sku:
                return Response({
                    "answer": f"इकाई {unit} सेट हो गई। {p_data['name']} का SKU कोड क्या रखें? (जैसे 'ATTA01', या 'auto')" if hindi else f"Unit set to {unit}. What SKU code should I use for {p_data['name']}? (e.g. 'ATTA01', or say 'auto')",
                    "pending_action": {"type": "add_product", "step": "sku", "data": p_data},
                })
            return Response({
                "answer": f"SKU {sku} सेट हो गया। रीऑर्डर स्तर (न्यूनतम स्टॉक अलर्ट) क्या रखें? (जैसे '10' या '0')" if hindi else f"SKU set to {sku}. What is the reorder level (minimum stock alert)? (e.g. '10' or '0')",
                "pending_action": {"type": "add_product", "step": "reorder", "data": p_data},
            })
        return handle_add_product_command(business, role, f"add product {name} SKU {sku} unit {unit} reorder {reorder_raw}", hindi)
    if intent == "add_contact" and data.get("name"):
        kind = str(data.get("kind", "customer")).lower()
        return handle_add_contact_command(business, role, f"add {kind} {data['name']}", hindi)
    if intent == "expense" and data.get("amount"):
        memo = str(data.get("memo") or "expense")
        return handle_expense_command(business, role, f"expense {data['amount']} for {memo}", hindi)
    if intent == "purchase" and data.get("product_name") and data.get("quantity") and data.get("price") and data.get("supplier_name"):
        return handle_purchase_command(business, role, f"purchase {data['quantity']} {data['product_name']} from {data['supplier_name']} at {data['price']}", hindi)
    if intent == "outstanding":
        return handle_outstanding_query(business, role, hindi)
    if intent == "profit":
        return handle_profit_query(business, role, hindi)
    if intent == "advice":
        return handle_advice_or_schemes(business, "business advice", hindi)
    if intent == "schemes":
        return handle_advice_or_schemes(business, "government schemes", hindi)
    if intent == "receipt" and data.get("customer_name") and data.get("amount"):
        return handle_receipt_command(business, role, f"receipt {data['amount']} from {data['customer_name']}", hindi)
    if intent == "delete_product" and data.get("name"):
        return handle_delete_product_command(business, role, f"delete product {data['name']}", hindi)
    if intent == "add_employee" and data.get("name"):
        cmd = f"add employee {data['name']}"
        if data.get("code"):
            cmd += f" code {data['code']}"
        if data.get("basic_pay"):
            cmd += f" salary {data['basic_pay']}"
        return handle_add_employee_command(business, role, cmd, hindi)
    resp_data = {"clarification": str(data.get("message") or ("कृपया आदेश स्पष्ट रूप से दोहराएं।" if hindi else "Could not match that command. Please include product, customer or amount."))}
    if data.get("navigate"):
        tab = TAB_MAP.get(str(data["navigate"]).lower())
        if tab:
            resp_data["navigate"] = tab
            resp_data["answer"] = resp_data.pop("clarification")
    return Response(resp_data)


@api_view(["POST"])
def draft(request, pk):
    business, role = access(request, pk)
    require(role, TRADING)
    text = serializers.CharField(max_length=500).run_validation(request.data.get("text"))
    lang_param = request.data.get("language")
    hindi = (
        lang_param == "hi-IN"
        or bool(re.search(r"[\u0900-\u097f]", text))
        or (not lang_param and any(k in (business.language or "").lower() for k in ("hindi", "हिन्दी", "hinglish")))
    )
    previous = {}
    if request.data.get("previous"):
        fields = SaleTerms(data=request.data["previous"])
        fields.is_valid(raise_exception=True)
        previous = fields.data

    credit_ctx = {}
    if request.data.get("credit_context"):
        ctx = CreditContext(data=request.data["credit_context"])
        ctx.is_valid(raise_exception=True)
        credit_ctx = ctx.validated_data

    pending_action = request.data.get("pending_action")
    if isinstance(pending_action, dict) and pending_action.get("type"):
        pending_res = handle_pending_action(business, role, text, pending_action, hindi)
        if pending_res is not None:
            return with_agent(pending_res, "Orchestrator Agent")

    if request.data.get("provider") == "gemini":
        from .cloud import ProviderUnavailable, api_key
        api_key("GEMINI_API_KEY")
        try:
            return with_agent(execute_gemini_intent(business, role, text, lang_param or ("hi-IN" if hindi else "en-IN"), previous, credit_ctx, hindi), "Gemini Orchestrator")
        except ProviderUnavailable:
            pass

    question = " ".join(normalize_numbers(text).split())

    hsn = handle_hsn_sac_query(question, hindi)
    if hsn is not None:
        return hsn

    leave_res = handle_leave_command(business, role, question, hindi)
    if leave_res is not None:
        return leave_res

    book_answer = handle_book_queries(business, role, question, hindi)
    if book_answer is not None:
        return with_agent(book_answer, "GST & Tax Agent" if "gst" in question.lower() or "tax" in question.lower() else "Inventory Agent" if "reorder" in question.lower() else "Finance Agent")

    emp_query = handle_employees_query(business, role, question, hindi)
    if emp_query is not None:
        return with_agent(emp_query, "Payroll Agent")

    nav = handle_navigation(question, hindi)
    if nav is not None:
        return with_agent(nav, "Orchestrator Agent")

    stock = re.fullmatch(r"(?:stock(?: of)?|स्टॉक)\s+(.+)", question, re.I)
    if stock:
        return with_agent(stock_query_response(business, canonical_product_name(stock[1]), hindi), "Inventory Agent")

    cash = question.casefold() in {"cash balance", "cash on hand", "नकद शेष", "नकद राशि"}
    sales = question.casefold() in {"today's sales", "today’s sales", "todays sales", "sales today", "आज की बिक्री"}
    if cash or sales:
        return with_agent(cash_or_sales_response(business, role, "cash" if cash else "sales", hindi), "Finance Agent")

    if re.fullmatch(
        r"(?:who\s+owes\s+me|outstanding|baki\s+paisa|kitna\s+baki|बकाया|उधार\s+कितना|kisne\s+dena\s+hai|receivables|dues|customer\s+dues|total\s+dues|kiski\s+udhari\s+baki|kisne\s+paisa\s+dena\s+hai)",
        question, re.I,
    ):
        return with_agent(handle_outstanding_query(business, role, hindi), "CRM Agent")

    if re.fullmatch(
        r"(?:profit|P\s*&?\s*L|profit\s+(?:and\s+)?loss|munafa|मुनाफा|लाभ|profit\s+kitna|kitna\s+kamaya|what(?:'s|s)?\s+my\s+profit|aaj\s+kitna\s+kamaya|total\s+(?:sales|kamai)|कितना\s+कमाया|कमाई|kamai|net\s+profit|gross\s+profit)",
        question, re.I,
    ):
        return with_agent(handle_profit_query(business, role, hindi), "Finance Agent")

    credit_response = handle_credit_command(business, question, hindi)
    if credit_response is not None:
        return with_agent(credit_response, "CRM Agent")

    add_prod = handle_add_product_command(business, role, question, hindi)
    if add_prod is not None:
        return with_agent(add_prod, "Inventory Agent")

    del_prod = handle_delete_product_command(business, role, question, hindi)
    if del_prod is not None:
        return with_agent(del_prod, "Inventory Agent")

    add_emp = handle_add_employee_command(business, role, question, hindi)
    if add_emp is not None:
        return with_agent(add_emp, "Payroll Agent")

    incomplete = handle_incomplete_intent(question, hindi)
    if incomplete is not None:
        return with_agent(incomplete, "Orchestrator Agent")

    add_cont = handle_add_contact_command(business, role, question, hindi)
    if add_cont is not None:
        return with_agent(add_cont, "CRM Agent")

    expense = handle_expense_command(business, role, question, hindi)
    if expense is not None:
        return with_agent(expense, "Finance Agent")

    receipt = handle_receipt_command(business, role, question, hindi)
    if receipt is not None:
        return with_agent(receipt, "Finance Agent")

    advice = handle_advice_or_schemes(business, question, hindi)
    if advice is not None:
        return with_agent(advice, "Growth & Compliance Agent")

    emi_udyam = handle_emi_or_udyam_query(question, hindi)
    if emi_udyam is not None:
        return emi_udyam

    purchase = handle_purchase_command(business, role, question, hindi)
    if purchase is not None:
        return with_agent(purchase, "Inventory Agent")

    tax = re.search(
        r"(?:^|\s+)(?:add\s+)?(?:gst\s+)?(\d+(?:\.\d{1,2})?)\s*(?:%|percent)?(?:\s+gst)?(?:\s+(interstate|intrastate|ut))?(?:\s+lagao)?[.!।]?$",
        text, re.I,
    )
    if tax and re.search(r"\bgst\b", text[tax.start():], re.I):
        text = text[:tax.start()].strip()
        if not text and previous:
            text = f"sell {previous['quantity']} {previous['product_name']} at {previous['price']}"
    else:
        tax = None

    credit_sale = handle_credit_sale_with_product(business, normalize_numbers(text), hindi)
    invoke_state = {"business_id": business.pk, "text": text, "hindi": hindi, "previous": previous}
    if credit_sale:
        if credit_sale.get("clarification"):
            return Response({"clarification": credit_sale["clarification"], "terms": previous})
        invoke_state["text"] = credit_sale["sale_part"]
        invoke_state["contact_id"] = credit_sale["contact_id"]
        invoke_state["contact_name"] = credit_sale["contact_name"]
        invoke_state["new_customer"] = credit_sale["new_customer"]
        invoke_state["settlement"] = "credit"
    elif credit_ctx and not previous and not re.search(r"\b(?:at|@|beche|becha|dar|rupaye|rupees|rs)\b|बेचे|बेचा|दर|रुपये", text, re.I):
        qty_prod = re.fullmatch(rf"(?:(\d+(?:\.\d{{1,3}})?)\s+(?:{UNITS}\s+)?)?(.+)", normalize_numbers(text), re.I)
        if qty_prod:
            qty = Decimal(qty_prod[1] or "1")
            unit_price = money(credit_ctx["amount"] / qty)
            invoke_state["text"] = f"sell {qty} {canonical_product_name(qty_prod[2])} at {unit_price}"
            invoke_state["contact_id"] = credit_ctx.get("contact_id")
            invoke_state["contact_name"] = credit_ctx["contact_name"]
            if credit_ctx.get("new_customer"):
                invoke_state["new_customer"] = credit_ctx["contact_name"]
            invoke_state["settlement"] = "credit"
    elif previous.get("settlement") == "credit" and (previous.get("contact_id") or previous.get("new_customer")):
        invoke_state["contact_id"] = previous.get("contact_id")
        invoke_state["contact_name"] = previous.get("contact_name", "")
        invoke_state["new_customer"] = previous.get("new_customer", "")
        invoke_state["settlement"] = "credit"

    result = sale_graph().invoke(invoke_state)
    terms = {
        k: result[k]
        for k in ("product_name", "quantity", "price", "contact_id", "contact_name", "new_customer", "settlement")
        if k in result
    }
    if result.get("clarification"):
        if os.getenv("GEMINI_API_KEY", "").strip():
            from .cloud import ProviderUnavailable
            try:
                return execute_gemini_intent(business, role, text, lang_param or ("hi-IN" if hindi else "en-IN"), previous, credit_ctx, hindi)
            except ProviderUnavailable:
                pass
        return Response({"clarification": result["clarification"], "terms": terms})
    proposal = result["proposal"]
    if tax:
        proposal["tax_treatment"] = (tax[2] or "intrastate").lower()
        for line in proposal["lines"]:
            line["gst_rate"] = tax[1]
    return Response({"proposal": proposal, "terms": terms})
