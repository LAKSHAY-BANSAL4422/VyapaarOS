from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import UserCreationForm
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.models import OuterRef, Subquery
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from redis import Redis, RedisError
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import Business


class BusinessProfile(serializers.ModelSerializer):
    class Meta:
        model = Business
        fields = ["id", "name", "category", "state", "language"]


def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2).ping()
    except (OperationalError, RedisError):
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ready"})


@never_cache
@api_view(["GET"])
@permission_classes([AllowAny])
def session(request):
    return Response({"username": request.user.get_username() if request.user.is_authenticated else None,
                     "recovery_email": request.user.email if request.user.is_authenticated else "",
                     "csrf": get_token(request)})


@never_cache
@api_view(["POST"])
@permission_classes([AllowAny])
@csrf_protect
def register(request):
    form = UserCreationForm({"username": request.data.get("username"), "password1": request.data.get("password"),
                             "password2": request.data.get("password")})
    if not form.is_valid():
        return Response({"detail": " ".join(message for errors in form.errors.values() for message in errors)}, status=400)
    try:
        with transaction.atomic():
            user = form.save()
    except IntegrityError:
        return Response({"detail": "This username is already registered."}, status=409)
    login(request, user)
    return Response({"username": user.username}, status=201)


@never_cache
@api_view(["POST"])
@permission_classes([AllowAny])
@csrf_protect
def sign_in(request):
    user = authenticate(request, username=request.data.get("username"), password=request.data.get("password"))
    if user is None:
        return Response({"detail": "Check your username and password."}, status=400)
    login(request, user)
    return Response({"username": user.username})


@api_view(["POST"])
def sign_out(request):
    logout(request)
    return Response(status=204)


@never_cache
@api_view(["GET", "POST"])
def businesses(request):
    if request.method == "GET":
        from .commerce import accessible
        from .commerce_models import Membership
        membership_role = Membership.objects.filter(user=request.user, business_id=OuterRef("pk")).values("role")[:1]
        records = accessible(request.user).annotate(member_role=Subquery(membership_role)).order_by("id")
        return Response([{**BusinessProfile(record).data, "owned": record.owner_id == request.user.pk,
                          "role": "owner" if record.owner_id == request.user.pk else record.member_role}
                         for record in records])
    profile = BusinessProfile(data=request.data)
    profile.is_valid(raise_exception=True)
    profile.save(owner=request.user)
    return Response(profile.data, status=201)


@api_view(["GET"])
@permission_classes([AllowAny])
def preview(request):
    record = Business.objects.filter(public_demo=True).order_by("id").first()
    if record is None:
        return Response({"detail": "Preview unavailable"}, status=503)
    from .commerce_models import Entry, Posting
    from django.db.models import Sum
    sales=Entry.objects.filter(business=record,kind="sale").order_by("date")
    dues=Posting.objects.filter(entry__business=record,account="receivables").aggregate(net=Sum("amount"))["net"]
    return Response({**BusinessProfile(record).data,"sales":[{"date":s.date,"amount":str(s.total)} for s in sales[:90]],
                     "outstanding":str(dues or "0.00")})
