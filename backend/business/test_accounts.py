from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import AccountLink


class AccountRecoveryTests(TestCase):
    def setUp(self):
        self.api = APIClient(enforce_csrf_checks=True)
        self.user = get_user_model().objects.create_user("account-owner", password="Old test password 547!")
        self.api.force_login(self.user)

    def post(self, action, **data):
        csrf = self.api.get("/api/session/").json()["csrf"]
        return self.api.post(f"/api/account/{action}/", data, format="json", HTTP_X_CSRFTOKEN=csrf)

    def newest_token(self):
        return mail.outbox[-1].body.split("#token=")[1].split()[0]

    def request_email(self):
        return self.post("email", email="owner@example.test", password="Old test password 547!")

    def test_full_flow_and_single_use(self):
        self.assertEqual(self.request_email().status_code, 204)
        token = self.newest_token()
        self.assertEqual(self.post("verify", token=token).status_code, 204)
        self.assertEqual(self.post("verify", token=token).status_code, 400)
        self.assertEqual(self.post("forgot", username=self.user.username).status_code, 204)
        token = self.newest_token()
        self.assertEqual(mail.outbox[-1].to, ["owner@example.test"])
        self.assertEqual(self.post("verify", token=token).status_code, 400)
        self.assertEqual(self.post("reset", token=token, password="123", confirm="123").status_code, 400)
        password = "New test password 873!"
        self.assertEqual(self.post("reset", token=token, password=password, confirm=password).status_code, 204)
        self.assertIsNone(self.api.get("/api/session/").json()["username"])
        self.assertEqual(self.post("reset", token=token, password=password, confirm=password).status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(password))

    def test_unconfirmed_expired_and_unknown(self):
        self.assertEqual(self.request_email().status_code, 204)
        self.assertEqual(self.request_email().status_code, 204)
        self.assertEqual(len(mail.outbox), 1)
        AccountLink.objects.update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.post("verify", token=self.newest_token()).status_code, 400)
        for username in [self.user.username, "unknown-owner"]:
            self.assertEqual(self.post("forgot", username=username).status_code, 204)
        self.assertEqual(len(mail.outbox), 1)

    def test_address_requires_reauthentication_and_public_actions_require_csrf(self):
        result = self.post("email", email="other@example.test", password="wrong")
        self.assertEqual(result.status_code, 400)
        self.assertFalse(AccountLink.objects.exists())
        self.api.logout()
        self.assertEqual(self.request_email().status_code, 403)
        for action in ["verify", "forgot", "reset"]:
            self.assertEqual(self.api.post(f"/api/account/{action}/", {}, format="json").status_code, 403)
