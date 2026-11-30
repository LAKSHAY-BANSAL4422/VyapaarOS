import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import SetPasswordForm
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import AccountLink

User = get_user_model()
INVALID_LINK = {"detail": "This link is invalid or has expired. Request a new email."}


def digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_link(user, purpose, email):
    # The caller locks the user row before issuing, replacing or consuming a link.
    now = timezone.now()
    recent = AccountLink.objects.filter(user=user, purpose=purpose, email=email,
                                        issued_at__gt=now - timedelta(minutes=1))
    if recent.exists():
        return
    token = secrets.token_urlsafe(32)
    AccountLink.objects.update_or_create(user=user, purpose=purpose, defaults={
        "email": email, "digest": digest(token), "expires_at": now + timedelta(minutes=30)})
    route, subject = ("verify-email", "Verify your VyapaarOS email") if purpose == "verify" else (
        "reset-password", "Reset your VyapaarOS password")
    link = f"{settings.WEB_ORIGIN}/{route}#token={token}"
    send_mail(subject, f"Account: {user.username}\n\n{link}\n\nThis link expires in 30 minutes.",
              settings.DEFAULT_FROM_EMAIL, [email])


@never_cache
@api_view(["POST"])
@transaction.atomic
def request_verification(request):
    user = User.objects.select_for_update().get(pk=request.user.pk)
    email = serializers.EmailField(max_length=254).run_validation(request.data.get("email"))
    if not user.check_password(request.data.get("password") or ""):
        return Response({"detail": "Check your current password."}, status=400)
    issue_link(user, "verify", email)
    return Response(status=204)


def locked_link(request, purpose):
    token = request.data.get("token")
    if not isinstance(token, str) or len(token) != 43:
        return None
    matches = AccountLink.objects.filter(purpose=purpose, digest=digest(token))
    user_id = matches.values_list("user_id", flat=True).first()
    if user_id is None:
        return None
    user = User.objects.select_for_update().filter(pk=user_id, is_active=True).first()
    if user is None:
        return None
    link = matches.filter(user=user, expires_at__gt=timezone.now()).first()
    return (user, link) if link else None


@never_cache
@api_view(["POST"])
@permission_classes([AllowAny])
@csrf_protect
@transaction.atomic
def verify_email(request):
    match = locked_link(request, "verify")
    if not match:
        return Response(INVALID_LINK, status=400)
    user, link = match
    user.email = link.email
    user.save(update_fields=["email"])
    AccountLink.objects.filter(user=user).delete()
    return Response(status=204)


@never_cache
@api_view(["POST"])
@permission_classes([AllowAny])
@csrf_protect
@transaction.atomic
def forgot_password(request):
    username = serializers.CharField(max_length=150).run_validation(request.data.get("username"))
    user = User.objects.select_for_update().filter(username=username, is_active=True).first()
    if user and user.email and user.has_usable_password():
        issue_link(user, "reset", user.email)
    return Response(status=204)


@never_cache
@api_view(["POST"])
@permission_classes([AllowAny])
@csrf_protect
@transaction.atomic
def reset_password(request):
    match = locked_link(request, "reset")
    if not match:
        return Response(INVALID_LINK, status=400)
    user, link = match
    if user.email != link.email:
        return Response(INVALID_LINK, status=400)
    form = SetPasswordForm(user, {"new_password1":request.data.get("password"),
                                  "new_password2":request.data.get("confirm")})
    if not form.is_valid():
        return Response({"detail":" ".join(msg for errors in form.errors.values() for msg in errors)}, status=400)
    form.save()
    AccountLink.objects.filter(user=user).delete()
    return Response(status=204)
