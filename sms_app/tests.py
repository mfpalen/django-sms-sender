"""
Automated tests for the SMS app. The provider APIs (TextBee, Semaphore, Twilio) are mocked, so the tests
never send a real SMS and need no credentials or internet connection.

Run with:  python manage.py test sms_app
"""

from types import SimpleNamespace
from unittest import mock

import requests
from django.test import TestCase, override_settings
from django.urls import reverse
from twilio.base.exceptions import TwilioRestException

from .forms import normalize_phone_number
from .models import Contact, SmsMessage

TWILIO_OK = dict(
    SMS_BACKEND="twilio",
    TWILIO_ACCOUNT_SID="ACtest000000000000000000000000000",
    TWILIO_AUTH_TOKEN="test-token",
    TWILIO_PHONE_NUMBER="+15005550006",
    TWILIO_MESSAGING_SERVICE_SID="",
    SMS_DEFAULT_COUNTRY_CODE="63",
)


def rest_error(code, status=400):
    return TwilioRestException(status=status, uri="/Messages.json", msg="provider error", code=code)


@override_settings(**TWILIO_OK)
class PhoneNumberValidationTests(TestCase):
    def test_accepts_e164(self):
        self.assertEqual(normalize_phone_number("+639171234567"), "+639171234567")

    def test_converts_local_ph_number(self):
        self.assertEqual(normalize_phone_number("0917-123-4567"), "+639171234567")

    def test_strips_spaces_and_brackets(self):
        self.assertEqual(normalize_phone_number("+1 (415) 555-0100"), "+14155550100")

    def test_rejects_letters_and_short_numbers(self):
        from django import forms

        for bad in ["abc", "+12", "+63917abc4567", "++639171234567", "+0123456789"]:
            with self.subTest(bad=bad), self.assertRaises(forms.ValidationError):
                normalize_phone_number(bad)


@override_settings(**TWILIO_OK)
class SendSmsViewTests(TestCase):
    url = reverse("sms_app:send")

    def post(self, phone="+639171234567", message="Hello from Django!", **extra):
        return self.client.post(self.url, {"phone_number": phone, "message": message, **extra}, follow=True)

    def test_form_page_loads_with_csrf(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Send SMS")
        self.assertContains(response, "csrfmiddlewaretoken")

    @mock.patch("twilio.rest.Client")
    def test_valid_submission_is_reported_as_submitted_not_delivered(self, client_cls):
        client_cls.return_value.messages.create.return_value = SimpleNamespace(sid="SM123", status="queued")
        response = self.post()
        client_cls.return_value.messages.create.assert_called_once_with(
            to="+639171234567", body="Hello from Django!", from_="+15005550006"
        )
        self.assertContains(response, "was submitted to the SMS provider")
        self.assertContains(response, "Delivery is not yet confirmed")
        self.assertNotContains(response, "Delivered (confirmed")
        sms = SmsMessage.objects.get()
        self.assertEqual((sms.status, sms.provider_sid, sms.provider_status), ("submitted", "SM123", "queued"))

    @mock.patch("twilio.rest.Client")
    def test_empty_phone_number_is_rejected(self, client_cls):
        response = self.post(phone="")
        self.assertContains(response, "Please enter the recipient&#x27;s phone number")
        client_cls.assert_not_called()
        self.assertFalse(SmsMessage.objects.exists())

    @mock.patch("twilio.rest.Client")
    def test_empty_message_is_rejected(self, client_cls):
        for blank in ["", "    "]:
            response = self.post(message=blank)
            self.assertContains(response, "The message cannot be empty")
        client_cls.assert_not_called()

    @mock.patch("twilio.rest.Client")
    def test_invalid_phone_format_is_rejected(self, client_cls):
        response = self.post(phone="12ab")
        self.assertContains(response, "Enter a valid phone number")
        client_cls.assert_not_called()

    @mock.patch("twilio.rest.Client")
    def test_too_long_message_is_rejected(self, client_cls):
        response = self.post(message="x" * 1601)
        self.assertContains(response, "at most 1600 characters")
        client_cls.assert_not_called()

    @override_settings(TWILIO_ACCOUNT_SID="", TWILIO_AUTH_TOKEN="")
    def test_missing_credentials_are_handled(self):
        response = self.post()
        self.assertContains(response, "SMS was not sent")
        self.assertContains(response, "TWILIO_ACCOUNT_SID")
        self.assertEqual(SmsMessage.objects.get().status, "failed")

    @mock.patch("twilio.rest.Client")
    def test_wrong_credentials_do_not_leak_secrets(self, client_cls):
        client_cls.return_value.messages.create.side_effect = rest_error(20003, status=401)
        response = self.post()
        self.assertContains(response, "rejected the API credentials")
        self.assertNotContains(response, "test-token")
        self.assertNotContains(response, "ACtest000000000000000000000000000")

    @mock.patch("twilio.rest.Client")
    def test_provider_rejects_invalid_number(self, client_cls):
        client_cls.return_value.messages.create.side_effect = rest_error(21211)
        response = self.post(phone="+15005550001")
        self.assertContains(response, "recipient phone number is not valid")
        self.assertEqual(SmsMessage.objects.get().error_code, "21211")

    @mock.patch("twilio.rest.Client")
    def test_trial_account_unverified_number(self, client_cls):
        client_cls.return_value.messages.create.side_effect = rest_error(21608)
        response = self.post()
        self.assertContains(response, "trial account can only send to verified numbers")

    @mock.patch("twilio.rest.Client")
    def test_network_error_is_handled(self, client_cls):
        client_cls.return_value.messages.create.side_effect = requests.exceptions.ConnectionError("down")
        response = self.post()
        self.assertContains(response, "Could not connect to the SMS provider")
        # The user's input is kept so they can retry.
        self.assertContains(response, "Hello from Django!")

    @mock.patch("twilio.rest.Client")
    def test_unknown_provider_error_is_handled(self, client_cls):
        client_cls.return_value.messages.create.side_effect = rest_error(99999)
        response = self.post()
        self.assertContains(response, "rejected the message (error 99999)")

    @mock.patch("twilio.rest.Client")
    def test_messaging_service_sid_is_used_when_set(self, client_cls):
        client_cls.return_value.messages.create.return_value = SimpleNamespace(sid="SM9", status="accepted")
        with self.settings(TWILIO_MESSAGING_SERVICE_SID="MGabc"):
            self.post()
        client_cls.return_value.messages.create.assert_called_once_with(
            to="+639171234567", body="Hello from Django!", messaging_service_sid="MGabc"
        )

    def test_post_without_csrf_token_is_rejected(self):
        from django.test import Client

        strict = Client(enforce_csrf_checks=True)
        response = strict.post(self.url, {"phone_number": "+639171234567", "message": "hi"})
        self.assertEqual(response.status_code, 403)

    @override_settings(SMS_BACKEND="console")
    def test_console_backend_sends_nothing(self):
        with mock.patch("twilio.rest.Client") as client_cls:
            response = self.post()
        client_cls.assert_not_called()
        self.assertContains(response, "Test mode")
        self.assertTrue(SmsMessage.objects.get().provider_sid.startswith("CONSOLE-"))


@override_settings(**TWILIO_OK)
class HistoryAndStatusTests(TestCase):
    def setUp(self):
        self.sms = SmsMessage.objects.create(
            recipient="+639171234567", body="Hi", status="submitted", provider_sid="SM1", provider_status="queued",
            backend="twilio",
        )
        SmsMessage.objects.create(recipient="+639170000000", body="x", status="failed", error_message="Oops")

    def test_history_dashboard(self):
        response = self.client.get(reverse("sms_app:history"))
        self.assertContains(response, "Submitted, awaiting delivery (queued)")
        self.assertContains(response, "Failed (not sent)")
        self.assertEqual(response.context["stats"]["total"], 2)

    def test_history_filter(self):
        response = self.client.get(reverse("sms_app:history"), {"status": "failed"})
        self.assertEqual(len(response.context["sms_list"]), 1)

    @mock.patch("twilio.rest.Client")
    def test_refresh_status_marks_delivered_only_when_provider_confirms(self, client_cls):
        client_cls.return_value.messages.return_value.fetch.return_value = SimpleNamespace(
            status="delivered", error_code=None, error_message=None
        )
        response = self.client.post(reverse("sms_app:refresh_status", args=[self.sms.pk]), follow=True)
        self.assertContains(response, "Delivered (confirmed by provider)")
        self.sms.refresh_from_db()
        self.assertTrue(self.sms.is_delivered)

    @mock.patch("twilio.rest.Client")
    def test_refresh_status_undelivered(self, client_cls):
        client_cls.return_value.messages.return_value.fetch.return_value = SimpleNamespace(
            status="undelivered", error_code=30003, error_message="Unreachable handset"
        )
        self.client.post(reverse("sms_app:refresh_status", args=[self.sms.pk]))
        self.sms.refresh_from_db()
        self.assertEqual(self.sms.delivery_label, "Not delivered (undelivered)")
        self.assertEqual(self.sms.error_code, "30003")

    def test_refresh_requires_post(self):
        response = self.client.get(reverse("sms_app:refresh_status", args=[self.sms.pk]))
        self.assertEqual(response.status_code, 405)


@override_settings(**TWILIO_OK)
class ContactTests(TestCase):
    def test_add_contact_normalizes_number(self):
        self.client.post(reverse("sms_app:contacts"), {"name": "Maria", "phone_number": "09171234567"})
        self.assertEqual(Contact.objects.get().phone_number, "+639171234567")

    def test_duplicate_and_invalid_contacts_rejected(self):
        Contact.objects.create(name="A", phone_number="+639171234567")
        r = self.client.post(reverse("sms_app:contacts"), {"name": "B", "phone_number": "+639171234567"})
        self.assertContains(r, "already exists")
        r = self.client.post(reverse("sms_app:contacts"), {"name": "C", "phone_number": "hello"})
        self.assertContains(r, "Enter a valid phone number")
        self.assertEqual(Contact.objects.count(), 1)

    @mock.patch("twilio.rest.Client")
    def test_send_to_saved_contact(self, client_cls):
        client_cls.return_value.messages.create.return_value = SimpleNamespace(sid="SM5", status="queued")
        contact = Contact.objects.create(name="Juan", phone_number="+639181112222")
        self.client.post(reverse("sms_app:send"), {"contact": contact.pk, "phone_number": "", "message": "Hi Juan"})
        self.assertEqual(SmsMessage.objects.get().contact, contact)
        self.assertEqual(client_cls.return_value.messages.create.call_args.kwargs["to"], "+639181112222")

    def test_delete_contact(self):
        contact = Contact.objects.create(name="Juan", phone_number="+639181112222")
        self.client.post(reverse("sms_app:delete_contact", args=[contact.pk]))
        self.assertFalse(Contact.objects.exists())


def fake_response(status_code=200, payload=None):
    response = mock.Mock(status_code=status_code)
    response.json.return_value = payload
    return response


TEXTBEE_OK = dict(SMS_BACKEND="textbee", TEXTBEE_API_KEY="tb-secret-key", TEXTBEE_DEVICE_ID="dev123")


@override_settings(**TEXTBEE_OK)
class TextBeeBackendTests(TestCase):
    url = reverse("sms_app:send")

    def post(self, message="Hello from TextBee!"):
        return self.client.post(self.url, {"phone_number": "09171234567", "message": message}, follow=True)

    @mock.patch("sms_app.services.requests.post")
    def test_send_success_is_reported_as_submitted(self, post):
        post.return_value = fake_response(201, {"data": {"success": True, "smsBatchId": "B1", "recipientCount": 1}})
        response = self.post()
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://api.textbee.dev/api/v1/gateway/send-sms")
        self.assertEqual(kwargs["headers"]["x-api-key"], "tb-secret-key")
        self.assertEqual(kwargs["json"], {"recipients": ["+639171234567"], "message": "Hello from TextBee!",
                                          "deviceId": "dev123"})
        self.assertContains(response, "was submitted to the SMS provider")
        sms = SmsMessage.objects.get()
        self.assertEqual((sms.backend, sms.provider_sid, sms.provider_status), ("textbee", "B1", "pending"))

    @override_settings(TEXTBEE_SIM_SLOT="1")
    @mock.patch("sms_app.services.requests.post")
    def test_sim_slot_is_sent(self, post):
        post.return_value = fake_response(201, {"data": {"success": True, "smsBatchId": "B9"}})
        self.post()
        self.assertEqual(post.call_args.kwargs["json"]["simSlotIndex"], 1)

    @override_settings(TEXTBEE_API_KEY="")
    def test_missing_api_key(self):
        self.assertContains(self.post(), "Missing setting(s): TEXTBEE_API_KEY")

    @mock.patch("sms_app.services.requests.post")
    def test_wrong_api_key_does_not_leak(self, post):
        post.return_value = fake_response(401, {"error": "Unauthorized", "code": "AUTH_INVALID"})
        response = self.post()
        self.assertContains(response, "TextBee rejected the API key")
        self.assertNotContains(response, "tb-secret-key")

    @mock.patch("sms_app.services.requests.post")
    def test_phone_offline(self, post):
        post.return_value = fake_response(400, {"success": False, "error": "No enabled device found."})
        self.assertContains(self.post(), "TextBee has no enabled phone")

    @mock.patch("sms_app.services.requests.post")
    def test_daily_limit(self, post):
        post.return_value = fake_response(429, {"message": "limit"})
        self.assertContains(self.post(), "limit reached")

    @mock.patch("sms_app.services.requests.post", side_effect=requests.exceptions.ConnectTimeout("t"))
    def test_network_error(self, post):
        self.assertContains(self.post(), "Could not connect to the SMS provider")

    @mock.patch("sms_app.services.requests.get")
    def test_refresh_status_delivered(self, get):
        sms = SmsMessage.objects.create(recipient="+639171234567", body="x", status="submitted",
                                        provider_sid="B1", provider_status="pending", backend="textbee")
        get.return_value = fake_response(200, {"data": [{"status": "delivered"}]})
        response = self.client.post(reverse("sms_app:refresh_status", args=[sms.pk]), follow=True)
        self.assertEqual(get.call_args.kwargs["params"]["smsBatchId"], "B1")
        self.assertContains(response, "Delivered (confirmed by provider)")

    @mock.patch("sms_app.services.requests.get")
    def test_refresh_status_failed(self, get):
        sms = SmsMessage.objects.create(recipient="+639171234567", body="x", status="submitted",
                                        provider_sid="B2", provider_status="pending", backend="textbee")
        get.return_value = fake_response(200, {"data": [{"status": "failed", "errorCode": "1",
                                                          "errorMessage": "No service"}]})
        self.client.post(reverse("sms_app:refresh_status", args=[sms.pk]))
        sms.refresh_from_db()
        self.assertEqual(sms.delivery_label, "Not delivered (failed)")


@override_settings(SMS_BACKEND="semaphore", SEMAPHORE_API_KEY="sem-secret", SEMAPHORE_SENDER_NAME="")
class SemaphoreBackendTests(TestCase):
    url = reverse("sms_app:send")

    def post(self, message="Good day from Semaphore"):
        return self.client.post(self.url, {"phone_number": "+639171234567", "message": message}, follow=True)

    @mock.patch("sms_app.services.requests.post")
    def test_send_success(self, post):
        post.return_value = fake_response(200, [{"message_id": 555, "status": "Pending"}])
        response = self.post()
        self.assertEqual(post.call_args.kwargs["data"]["number"], "639171234567")
        self.assertContains(response, "was submitted to the SMS provider")
        self.assertEqual(SmsMessage.objects.get().provider_sid, "555")

    @mock.patch("sms_app.services.requests.post")
    def test_message_starting_with_test_is_blocked(self, post):
        response = self.post(message="Test message")
        self.assertContains(response, "start with the word")
        post.assert_not_called()

    @mock.patch("sms_app.services.requests.post")
    def test_provider_error_dict(self, post):
        post.return_value = fake_response(200, {"number": ["The number format is invalid."]})
        self.assertContains(self.post(), "recipient phone number is not valid")

    @mock.patch("sms_app.services.requests.get")
    def test_refresh_status(self, get):
        sms = SmsMessage.objects.create(recipient="+639171234567", body="x", status="submitted",
                                        provider_sid="555", provider_status="pending", backend="semaphore")
        get.return_value = fake_response(200, [{"message_id": 555, "status": "Sent"}])
        self.client.post(reverse("sms_app:refresh_status", args=[sms.pk]))
        sms.refresh_from_db()
        self.assertEqual(sms.provider_status, "sent")
        self.assertFalse(sms.is_delivered)  # "sent" is not proof of delivery
