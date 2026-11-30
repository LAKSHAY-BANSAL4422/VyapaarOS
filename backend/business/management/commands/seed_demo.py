from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from datetime import timedelta
from uuid import uuid4
from django.utils import timezone
from business.models import Business, BusinessSetup
from business.commerce import Operation, record
from business.commerce_models import Contact, Entry, Product
from business.practice import create_evaluator_demo, create_practice_business


class Command(BaseCommand):
    help = "Seed the public preview, or a private practice business for an existing business owner."

    def add_arguments(self, parser):
        parser.add_argument("--practice-for-business", type=int, metavar="ID",
                            help="Create or reopen a separate, writable demo for the owner of this business ID.")

    @transaction.atomic
    def handle(self, *args, **options):
        business_id = options.get("practice_for_business")
        if business_id is not None:
            source = Business.objects.filter(pk=business_id,public_demo=False,owner__is_active=True).first()
            if source is None:
                raise CommandError("Choose an existing private business with an active owner.")
            practice, created = create_practice_business(source.owner)
            self.stdout.write(f"{'Created' if created else 'Existing'} practice business: /workspace?business={practice.pk}")
            return
        owner, created = get_user_model().objects.get_or_create(username="__fictional_preview__",
                                                               defaults={"is_active": False})
        if owner.is_active:
            raise ValueError("Preview username already belongs to an active account")
        if created:
            owner.set_unusable_password()
            owner.save()
        business,_ = Business.objects.get_or_create(owner=owner, public_demo=True, defaults={
            "name": "Amba General Stores", "category": "Kirana store", "state": "Maharashtra"})
        Business.objects.select_for_update().get(pk=business.pk)
        if Entry.objects.filter(business=business).exists():
            create_evaluator_demo()
            return
        BusinessSetup.objects.get_or_create(business=business,defaults={"owner_name":"Demo owner","address":"Fictional market",
            "constitution":"Sole proprietorship","currency":"INR","gst_registered":False,"fiscal_start_month":4,
            "opening_cash":25000,"opening_bank":10000})
        tea,_=Product.objects.get_or_create(business=business,sku="DEMO-TEA",defaults={"name":"Assam tea","unit":"box","reorder_level":20})
        party,_=Contact.objects.get_or_create(business=business,name="Sample Café",kind="customer")
        start=timezone.localdate()-timedelta(days=84)
        def add(kind,date,**details):
            form=Operation(data={"kind":kind,"date":str(date),"request_id":str(uuid4()),**details})
            form.is_valid(raise_exception=True)
            return record(business,owner,form.validated_data)
        add("purchase",start,lines=[{"product":tea.pk,"quantity":120,"unit_price":"45.50"}])
        for week in range(12):
            date=start+timedelta(days=7*week+5)
            sale=add("sale",date,settlement="credit",contact=party.pk,due_date=str(date+timedelta(days=7)),
                     lines=[{"product":tea.pk,"quantity":4+week%5,"unit_price":65+week}])
            if week%3:
                add("receipt",date,reference=sale.pk,amount=str(sale.total),settlement="bank")
        create_evaluator_demo()
