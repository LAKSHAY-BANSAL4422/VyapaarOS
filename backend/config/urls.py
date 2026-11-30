from django.urls import path
from business import views
from business import accounts
from business import commerce
from business.reports import reports
from business.operations import operations
from business import documents
from business import payments
from business.statements import statement
from business.opening import opening
from business.tax import verify
from business.bank import bank
from business.overview import overview
from business.returns import return_goods
from business.alerts import alerts
from business.voice import draft
from business.cloud import explain, send_reminder, transcribe
from business.onboarding import setup

urlpatterns = [
    path("api/health/", views.health),
    path("api/session/", views.session),
    path("api/register/", views.register),
    path("api/login/", views.sign_in),
    path("api/logout/", views.sign_out),
    path("api/account/email/", accounts.request_verification),
    path("api/account/verify/", accounts.verify_email),
    path("api/account/forgot/", accounts.forgot_password),
    path("api/account/reset/", accounts.reset_password),
    path("api/businesses/", views.businesses),
    path("api/books/<int:pk>/", commerce.books),
    path("api/books/<int:pk>/overview/", overview),
    path("api/books/<int:pk>/alerts/", alerts),
    path("api/books/<int:pk>/outstanding/", commerce.outstanding_documents),
    path("api/books/<int:pk>/reports/", reports),
    path("api/books/<int:pk>/tax/", verify),
    path("api/books/<int:pk>/bank/", bank),
    path("api/books/<int:pk>/voice-draft/", draft),
    path("api/books/<int:pk>/transcribe/", transcribe),
    path("api/books/<int:pk>/explain/", explain),
    path("api/books/<int:pk>/opening/", opening),
    path("api/books/<int:pk>/statements/<int:contact_id>/", statement),
    path("api/books/<int:pk>/operations/", operations),
    path("api/books/<int:pk>/payments/", payments.payments),
    path("api/books/<int:pk>/reminders/send/", send_reminder),
    path("api/integrations/razorpay/webhook/", payments.webhook),
    path("api/books/<int:pk>/documents/", documents.documents),
    path("api/books/<int:pk>/documents/extract/", documents.extract),
    path("api/books/<int:pk>/documents/parse/", documents.parse_document),
    path("api/books/<int:pk>/transactions/", commerce.transact),
    path("api/books/<int:pk>/documents/<int:entry_id>/", commerce.document),
    path("api/books/<int:pk>/documents/<int:entry_id>/reverse/", commerce.reverse),
    path("api/books/<int:pk>/documents/<int:entry_id>/returns/", return_goods),
    path("api/books/<int:pk>/catalogue/<str:resource>/", commerce.catalogue),
    path("api/books/<int:pk>/products/<int:product_id>/", commerce.update_product),
    path("api/books/<int:pk>/contacts/<int:contact_id>/", commerce.update_contact),
    path("api/books/<int:pk>/products/<int:product_id>/history/", commerce.stock_history),
    path("api/books/<int:pk>/members/", commerce.members),
    path("api/onboarding/", setup),
    path("api/onboarding/<int:business_id>/", setup),
    path("api/demo/", views.preview),
]
