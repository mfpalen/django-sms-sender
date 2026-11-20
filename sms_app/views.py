from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import services
from .forms import MAX_MESSAGE_LENGTH, ContactForm, SmsForm
from .models import Contact, SmsMessage


def send_sms_view(request):
    """Show the SMS form (GET) and process a submission (POST)."""
    if request.method == "POST":
        form = SmsForm(request.POST)
        if form.is_valid():
            to = form.cleaned_data["phone_number"]
            body = form.cleaned_data["message"]
            record = SmsMessage(
                recipient=to,
                body=body,
                contact=form.cleaned_data.get("contact"),
                backend=services.get_backend(),
            )
            try:
                result = services.send_sms(to, body)
            except services.SmsError as exc:
                record.status = SmsMessage.STATUS_FAILED
                record.error_code = exc.code
                record.error_message = exc.user_message
                record.save()
                messages.error(request, f"SMS was not sent. {exc.user_message}")
                # Keep what the user typed so they can fix it and retry.
                return render(request, "sms_app/send_sms.html", _send_context(form))

            record.status = SmsMessage.STATUS_SUBMITTED
            record.provider_sid = result.sid
            record.provider_status = result.status
            record.save()
            # Submission is NOT the same as delivery, so we say "submitted".
            messages.success(
                request,
                f"Your message to {to} was submitted to the SMS provider (status: {result.status}). "
                "Delivery is not yet confirmed; check the History page for updates.",
            )
            return redirect("sms_app:send")
        messages.error(request, "Please correct the errors below.")
    else:
        initial = {}
        contact_id = request.GET.get("contact", "")
        if contact_id.isdigit():
            contact = Contact.objects.filter(pk=contact_id).first()
            if contact:
                initial = {"contact": contact, "phone_number": contact.phone_number}
        form = SmsForm(initial=initial)
    return render(request, "sms_app/send_sms.html", _send_context(form))


def _send_context(form):
    return {
        "form": form,
        "max_length": MAX_MESSAGE_LENGTH,
        "recent": SmsMessage.objects.all()[:5],
        "contact_numbers": {str(c.pk): c.phone_number for c in Contact.objects.all()},
    }


def history_view(request):
    """Dashboard of previous sending attempts."""
    qs = SmsMessage.objects.select_related("contact")
    status_filter = request.GET.get("status", "")
    if status_filter in {SmsMessage.STATUS_SUBMITTED, SmsMessage.STATUS_FAILED}:
        qs = qs.filter(status=status_filter)
    stats = SmsMessage.objects.aggregate(
        total=Count("id"),
        submitted=Count("id", filter=Q(status=SmsMessage.STATUS_SUBMITTED)),
        failed=Count("id", filter=Q(status=SmsMessage.STATUS_FAILED)),
        delivered=Count("id", filter=Q(provider_status__in=SmsMessage.DELIVERED_STATUSES)),
    )
    return render(
        request,
        "sms_app/history.html",
        {"sms_list": qs[:100], "stats": stats, "status_filter": status_filter},
    )


@require_POST
def refresh_status_view(request, pk):
    """Ask the provider for the latest delivery status of one message."""
    sms = get_object_or_404(SmsMessage, pk=pk)
    if sms.status != SmsMessage.STATUS_SUBMITTED or not sms.provider_sid:
        messages.info(request, "This message was never submitted, so there is no status to check.")
        return redirect("sms_app:history")
    try:
        status, code, error = services.fetch_status(sms.provider_sid, backend=sms.backend)
    except services.SmsError as exc:
        messages.error(request, f"Could not refresh the status. {exc.user_message}")
        return redirect("sms_app:history")
    sms.provider_status = status
    if code:
        sms.error_code = code
        sms.error_message = error[:255]
    sms.save()
    messages.info(request, f"Status for message to {sms.recipient}: {sms.delivery_label}.")
    return redirect("sms_app:history")


def contacts_view(request):
    """List and add saved contacts."""
    if request.method == "POST":
        form = ContactForm(request.POST)
        if form.is_valid():
            contact = form.save()
            messages.success(request, f"Contact '{contact.name}' saved.")
            return redirect("sms_app:contacts")
        messages.error(request, "Please correct the errors below.")
    else:
        form = ContactForm()
    return render(request, "sms_app/contacts.html", {"form": form, "contacts": Contact.objects.all()})


@require_POST
def delete_contact_view(request, pk):
    contact = get_object_or_404(Contact, pk=pk)
    name = contact.name
    contact.delete()
    messages.success(request, f"Contact '{name}' deleted.")
    return redirect("sms_app:contacts")
