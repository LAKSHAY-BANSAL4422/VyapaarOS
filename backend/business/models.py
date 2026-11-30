from django.conf import settings
from django.db import models


class Business(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=80)
    state = models.CharField(max_length=80)
    language = models.CharField(max_length=40, default="English")
    created_at = models.DateTimeField(auto_now_add=True)
    public_demo = models.BooleanField(default=False)
    practice_demo = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner"], condition=models.Q(practice_demo=True),
                                               name="one_practice_business_per_owner")]


class BusinessSetup(models.Model):
    business = models.OneToOneField(Business, on_delete=models.CASCADE, related_name="setup")
    owner_name = models.CharField(max_length=120)
    constitution = models.CharField(max_length=80)
    address = models.CharField(max_length=500)
    currency = models.CharField(max_length=3)
    gst_registered = models.BooleanField()
    gstin = models.CharField(max_length=15, blank=True)
    fiscal_start_month = models.PositiveSmallIntegerField()
    opening_cash = models.DecimalField(max_digits=16, decimal_places=2)
    opening_bank = models.DecimalField(max_digits=16, decimal_places=2)
    inventory = models.TextField(blank=True)
    customers = models.TextField(blank=True)
    suppliers = models.TextField(blank=True)


class AccountLink(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    purpose = models.CharField(max_length=12)
    digest = models.CharField(max_length=64, unique=True)
    email = models.EmailField()
    expires_at = models.DateTimeField()
    issued_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "purpose"], name="one_account_link_per_purpose")]


from . import commerce_models  # Register the business operations models with Django.
