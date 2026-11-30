from django.db.models import Sum
from rest_framework.exceptions import ValidationError

from .commerce_models import StockBatch


def transaction_batch(product, row, purchasing, day):
    code = row.get("batch_code", "")
    expiry = row.get("expiry")
    if expiry and (not purchasing or not code):
        raise ValidationError("Enter an expiry date with a purchase batch code.")
    if not code:
        return None
    if purchasing:
        batch, _ = StockBatch.objects.get_or_create(product=product, code=code, defaults={"expiry":expiry})
        if expiry and expiry != batch.expiry:
            raise ValidationError("This batch already has a different expiry date.")
    else:
        batch = StockBatch.objects.filter(product=product, code=code).first()
        if not batch:
            raise ValidationError("Choose an existing batch for this product.")
        if batch.expiry and batch.expiry < day:
            raise ValidationError(f"Batch {code} has expired.")
    return batch


def move_stock(product, batch, quantity, value):
    # Each caller holds the business lock. Unassigned inventory includes pre-batch stock.
    if batch:
        batch.quantity += quantity
        if not 0 <= batch.quantity < 10**12:
            raise ValidationError(f"Quantity is outside the available range for batch {batch.code}.")
        batch.save(update_fields=["quantity"])
    elif quantity < 0:
        tracked = product.batches.aggregate(total=Sum("quantity"))["total"] or 0
        if product.quantity + quantity < tracked:
            raise ValidationError(f"Insufficient unassigned stock for {product.name}. Select a batch if applicable.")
    product.quantity += quantity
    product.stock_value += value
    if not 0 <= product.quantity < 10**12 or not 0 <= product.stock_value < 10**16:
        raise ValidationError("This movement exceeds the supported stock balance.")
    product.save(update_fields=["quantity", "stock_value"])
