from celery import shared_task

from .alerts import refresh_alerts
from .models import Business


@shared_task
def refresh_business_alerts():
    for business_id in Business.objects.filter(public_demo=False).values_list("pk",flat=True).iterator():
        refresh_alerts(business_id)
