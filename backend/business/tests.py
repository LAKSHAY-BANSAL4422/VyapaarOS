from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Business


class FoundationTests(TestCase):
    def setUp(self):
        self.api = APIClient(enforce_csrf_checks=True)
        self.account = {"username": "shopkeeper", "password": "a-local-test-passphrase-97"}
        self.profile = {"name": "West Street Store", "category": "Retail", "state": "Goa", "language": "Konkani"}

    def post(self, path, payload):
        csrf = self.api.get("/api/session/").json()["csrf"]
        return self.api.post(path, payload, format="json", HTTP_X_CSRFTOKEN=csrf)

    def test_account_and_profile_lifecycle(self):
        self.assertEqual(self.api.get("/api/businesses/").status_code, 403)
        self.assertEqual(self.post("/api/register/", self.account).status_code, 201)
        self.assertEqual(self.post("/api/businesses/", self.profile).status_code, 201)
        response = self.api.get("/api/businesses/")
        self.assertEqual(response.json()[0]["name"], self.profile["name"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(self.post("/api/logout/", {}).status_code, 204)
        self.assertEqual(self.api.get("/api/businesses/").status_code, 403)
        self.assertEqual(self.post("/api/login/", self.account).status_code, 200)
        self.assertEqual(len(self.api.get("/api/businesses/").json()), 1)

    def test_owner_isolation(self):
        other = get_user_model().objects.create_user("other")
        Business.objects.create(owner=other, **self.profile)
        self.post("/api/register/", self.account)
        self.assertEqual(self.api.get("/api/businesses/").json(), [])
        self.assertEqual(self.api.get("/api/demo/").status_code, 503)

    def test_csrf_required_for_account_actions(self):
        for action in ["login", "register"]:
            self.assertEqual(self.api.post(f"/api/{action}/", self.account, format="json").status_code, 403)
        self.post("/api/register/", self.account)
        self.assertEqual(self.api.post("/api/businesses/", self.profile, format="json").status_code, 403)

    def test_seed_idempotency(self):
        call_command("seed_demo")
        call_command("seed_demo")
        self.assertEqual(Business.objects.filter(public_demo=True).count(), 1)
        self.assertFalse(Business.objects.get(public_demo=True).owner.has_usable_password())
        self.assertEqual(Business.objects.filter(owner__username="evaluator").count(), 1)
        self.assertEqual(self.api.get("/api/demo/").json()["name"], "Amba General Stores")

    def test_private_practice_seed_is_writable_isolated_and_repeatable(self):
        from .commerce_models import Entry, Product
        from .models import BusinessSetup
        owner = get_user_model().objects.create_user("practice-owner")
        original = Business.objects.create(owner=owner,name="Existing store")
        call_command("seed_demo",practice_for_business=original.pk,verbosity=0)
        practice = Business.objects.get(owner=owner,practice_demo=True)
        self.assertFalse(practice.public_demo)
        self.assertFalse(BusinessSetup.objects.filter(business=original).exists())
        self.assertFalse(Entry.objects.filter(business=original).exists())
        entry_count = Entry.objects.filter(business=practice).count()
        self.api.force_authenticate(owner)
        path = f"/api/books/{practice.pk}/"
        invoice = Entry.objects.get(business=practice,memo="Canteen tea order")
        dues = self.api.get(path+"outstanding/",{"kind":"receipt","q":invoice.invoice_number}).data["rows"]
        self.assertEqual(dues[0]["due"],"325.00")
        voice = self.api.post(path+"voice-draft/",{"text":"sell 2 TEA at 100"},format="json")
        self.assertEqual(voice.data["proposal"]["lines"][0]["batch_code"],"T-01")
        product = Product.objects.get(business=practice,sku="TEA")
        self.assertEqual(self.api.patch(path+f"products/{product.pk}/",{"category":"Edited during practice"},format="json").status_code,200)
        call_command("seed_demo",practice_for_business=original.pk,verbosity=0)
        self.assertEqual(Business.objects.filter(owner=owner,practice_demo=True).count(),1)
        self.assertEqual(Entry.objects.filter(business=practice).count(),entry_count)
        product.refresh_from_db()
        self.assertEqual(product.category,"Edited during practice")
        self.api.force_authenticate(get_user_model().objects.create_user("different-owner"))
        self.assertEqual(self.api.get(path).status_code,404)

    def test_existing_profile_can_complete_setup_and_remains_private(self):
        self.post("/api/register/", self.account)
        pk = self.post("/api/businesses/", self.profile).json()["id"]
        path = f"/api/onboarding/{pk}/"
        payload = {**self.profile, "owner_name": "Owner", "constitution": "Partnership", "address": "11 Market Road",
                   "currency": "INR", "gst_registered": False, "fiscal_start_month": 4,
                   "opening_cash": "0.10", "opening_bank": "-10.25", "customers": "name,phone\nAnita,012345"}
        csrf = self.api.get("/api/session/").json()["csrf"]
        def save(data):
            return self.api.put(path, data, format="json", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(save(payload).status_code, 200)
        self.assertEqual(self.api.get(path).json()["customers"], payload["customers"])
        self.assertEqual(self.api.get(path).json()["opening_cash"], "0.10")
        self.assertEqual(save({**payload, "name":"Invalid update", "gst_registered":True}).status_code, 400)
        self.assertEqual(save({**payload, "inventory":"name,quantity\nRice,-1"}).status_code, 400)
        self.assertEqual(self.api.get(path).json()["name"], self.profile["name"])
        self.assertEqual(self.post("/api/onboarding/", {**payload,"opening_cash":"1.234"}).status_code, 400)
        self.assertEqual(Business.objects.count(), 1)
        self.post("/api/logout/", {})
        self.post("/api/register/", {**self.account, "username":"another-owner"})
        csrf = self.api.get("/api/session/").json()["csrf"]
        self.assertEqual(self.api.get(path).status_code, 404)
        self.assertEqual(save(payload).status_code, 404)
