from django.conf import settings

from .services import get_provider_name


def sms_settings(request):
    """Expose non-secret SMS settings to templates (never the credentials)."""
    return {"SMS_BACKEND": settings.SMS_BACKEND, "SMS_PROVIDER_NAME": get_provider_name()}
