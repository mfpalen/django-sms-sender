"""
SMS provider integration.

The views never talk to a provider directly; they call `send_sms()` and
`fetch_status()` here. The provider is chosen with the SMS_BACKEND setting:

  textbee   - TextBee (textbee.dev): free plan, sends through your own Android
              phone and SIM. Works in the Philippines.
  semaphore - Semaphore (semaphore.co): Philippine SMS gateway (paid credits).
  twilio    - Twilio (twilio.com).
  console   - offline test mode, nothing is sent.

Every provider problem is converted into an `SmsError` with a safe,
user-friendly message, so API keys and stack traces are never shown.
"""

import logging
import uuid
from dataclasses import dataclass

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT = 15  # seconds
USER_AGENT = "django-sms-sender/1.0"

PROVIDER_NAMES = {
    "textbee": "TextBee",
    "semaphore": "Semaphore",
    "twilio": "Twilio",
    "console": "Console (test mode)",
}

NETWORK_ERROR = "Could not connect to the SMS provider. Check your internet connection and try again."


class SmsError(Exception):
    """A sending problem with a message that is safe to show to the user."""

    def __init__(self, user_message, code=""):
        super().__init__(user_message)
        self.user_message = user_message
        self.code = str(code) if code else ""


class SmsConfigurationError(SmsError):
    """Credentials or sender settings are missing."""


@dataclass
class SmsResult:
    sid: str
    status: str


def get_backend():
    return getattr(settings, "SMS_BACKEND", "console")


def get_provider_name(backend=None):
    backend = backend or get_backend()
    return PROVIDER_NAMES.get(backend, backend)


def _require(*names):
    missing = [n for n in names if not getattr(settings, n, "")]
    if missing:
        raise SmsConfigurationError(
            "The SMS provider is not configured. Missing setting(s): " + ", ".join(missing) + ".",
            code="config",
        )


def _http_error(provider, status_code):
    """Generic safe messages for HTTP status codes."""
    if status_code in (401, 403):
        return SmsError(f"{provider} rejected the API key. Check the API key in your .env file.", code=status_code)
    if status_code == 429:
        return SmsError(f"{provider} limit reached (too many messages). Wait and try again later.", code=429)
    if status_code >= 500:
        return SmsError(f"{provider} is having problems right now. Please try again later.", code=status_code)
    return SmsError(f"{provider} rejected the message (HTTP {status_code}).", code=status_code)


def _json(response):
    try:
        return response.json()
    except ValueError:
        return None


# --------------------------------------------------------------------------
# TextBee  (https://textbee.dev)
# --------------------------------------------------------------------------
TEXTBEE_BASE_URL = "https://api.textbee.dev/api/v1"


def _textbee_headers():
    return {"x-api-key": settings.TEXTBEE_API_KEY, "Content-Type": "application/json", "User-Agent": USER_AGENT}


def _textbee_send(to, body):
    _require("TEXTBEE_API_KEY")
    payload = {"recipients": [to], "message": body}
    if settings.TEXTBEE_DEVICE_ID:
        payload["deviceId"] = settings.TEXTBEE_DEVICE_ID
    sim_slot = getattr(settings, "TEXTBEE_SIM_SLOT", "")
    if str(sim_slot).isdigit():
        payload["simSlotIndex"] = int(sim_slot)
    try:
        response = requests.post(
            f"{TEXTBEE_BASE_URL}/gateway/send-sms", json=payload, headers=_textbee_headers(), timeout=REQUEST_TIMEOUT
        )
    except requests.RequestException as exc:
        raise SmsError(NETWORK_ERROR, code="network") from exc

    data = _json(response) or {}
    if response.status_code == 400:
        detail = str(data.get("error") or data.get("message") or "").lower()
        if "device" in detail:
            raise SmsError(
                "TextBee has no enabled phone. Open the TextBee app on your Android phone, make sure it is "
                "registered, online and allowed to send SMS.",
                code="no_device",
            )
        if "verif" in detail:
            raise SmsError("Verify your TextBee account email before sending.", code="email_not_verified")
        raise SmsError("TextBee rejected the message. Check the phone number and message.", code=400)
    if response.status_code != 200 and response.status_code != 201:
        raise _http_error("TextBee", response.status_code)

    result = data.get("data") or {}
    batch_id = result.get("smsBatchId")
    if not result.get("success", True) or not batch_id:
        raise SmsError("TextBee did not accept the message. Please try again.", code="provider")
    # TextBee only queues the message for your phone; it is not delivered yet.
    return SmsResult(sid=str(batch_id), status="pending")


def _textbee_status(batch_id):
    _require("TEXTBEE_API_KEY")
    try:
        response = requests.get(
            f"{TEXTBEE_BASE_URL}/gateway/messages",
            params={"smsBatchId": batch_id, "limit": 1},
            headers=_textbee_headers(),
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise SmsError(NETWORK_ERROR, code="network") from exc
    if response.status_code != 200:
        raise _http_error("TextBee", response.status_code)

    data = _json(response) or {}
    items = data.get("data", data.get("messages", []))
    if isinstance(items, dict):
        items = items.get("messages") or items.get("data") or []
    if not items:
        return "pending", "", ""
    msg = items[0]
    return (
        str(msg.get("status") or "unknown").lower(),
        str(msg.get("errorCode") or ""),
        str(msg.get("errorMessage") or ""),
    )


# --------------------------------------------------------------------------
# Semaphore  (https://semaphore.co, Philippines)
# --------------------------------------------------------------------------
SEMAPHORE_BASE_URL = "https://api.semaphore.co/api/v4"


def _semaphore_send(to, body):
    _require("SEMAPHORE_API_KEY")
    if body.strip().upper().startswith("TEST"):
        # Semaphore silently ignores messages that start with "TEST".
        raise SmsError('Semaphore does not send messages that start with the word "TEST". Please reword it.',
                       code="test_word")
    params = {"apikey": settings.SEMAPHORE_API_KEY, "number": to.lstrip("+"), "message": body}
    if settings.SEMAPHORE_SENDER_NAME:
        params["sendername"] = settings.SEMAPHORE_SENDER_NAME
    try:
        response = requests.post(
            f"{SEMAPHORE_BASE_URL}/messages", data=params, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT
        )
    except requests.RequestException as exc:
        raise SmsError(NETWORK_ERROR, code="network") from exc
    if response.status_code != 200:
        raise _http_error("Semaphore", response.status_code)

    data = _json(response)
    # Success is a list with one object per recipient; errors come back as a dict.
    if not isinstance(data, list) or not data or "message_id" not in data[0]:
        text = str(data).lower()
        if "sender" in text:
            raise SmsError("Semaphore rejected the sender name. Use your approved sender name or leave it blank.",
                           code="sender_name")
        if "number" in text:
            raise SmsError("Semaphore says the recipient phone number is not valid.", code="invalid_number")
        if "credit" in text or "balance" in text:
            raise SmsError("Your Semaphore account does not have enough credits.", code="no_credits")
        raise SmsError("Semaphore rejected the message.", code="provider")
    first = data[0]
    return SmsResult(sid=str(first["message_id"]), status=str(first.get("status") or "pending").lower())


def _semaphore_status(message_id):
    _require("SEMAPHORE_API_KEY")
    try:
        response = requests.get(
            f"{SEMAPHORE_BASE_URL}/messages/{message_id}",
            params={"apikey": settings.SEMAPHORE_API_KEY},
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise SmsError(NETWORK_ERROR, code="network") from exc
    if response.status_code != 200:
        raise _http_error("Semaphore", response.status_code)
    data = _json(response)
    msg = data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else {})
    return str(msg.get("status") or "pending").lower(), "", ""


# --------------------------------------------------------------------------
# Twilio  (https://twilio.com)
# --------------------------------------------------------------------------
TWILIO_ERROR_MESSAGES = {
    20003: "Twilio rejected the API credentials. Check TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN.",
    21211: "The recipient phone number is not valid.",
    21212: "The sender phone number (TWILIO_PHONE_NUMBER) is not valid.",
    21408: "Sending SMS to this country is not enabled on the Twilio account.",
    21608: "This Twilio trial account can only send to verified numbers. Verify the recipient in the Twilio Console first.",
    21610: "The recipient has opted out of receiving messages from this sender.",
    21614: "The recipient number cannot receive SMS (it may be a landline).",
}


def _twilio_client():
    _require("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN")
    if not (settings.TWILIO_PHONE_NUMBER or settings.TWILIO_MESSAGING_SERVICE_SID):
        _require("TWILIO_PHONE_NUMBER")
    from twilio.rest import Client  # imported lazily so other backends work without it

    return Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)


def _translate_twilio_exception(exc):
    from twilio.base.exceptions import TwilioException, TwilioRestException

    if isinstance(exc, TwilioRestException):
        message = TWILIO_ERROR_MESSAGES.get(exc.code)
        if message is None:
            message = (TWILIO_ERROR_MESSAGES[20003] if exc.status == 401
                       else f"Twilio rejected the message (error {exc.code or exc.status}).")
        return SmsError(message, code=exc.code or exc.status)
    if isinstance(exc, requests.RequestException):
        return SmsError(NETWORK_ERROR, code="network")
    if isinstance(exc, TwilioException):
        return SmsError("Twilio returned an unexpected error. Please try again.", code="provider")
    return SmsError("An unexpected error occurred while sending the SMS.", code="unknown")


def _twilio_send(to, body):
    client = _twilio_client()
    params = {"to": to, "body": body}
    if settings.TWILIO_MESSAGING_SERVICE_SID:
        params["messaging_service_sid"] = settings.TWILIO_MESSAGING_SERVICE_SID
    else:
        params["from_"] = settings.TWILIO_PHONE_NUMBER
    try:
        message = client.messages.create(**params)
    except Exception as exc:  # noqa: BLE001 - converted to a safe message
        raise _translate_twilio_exception(exc) from exc
    return SmsResult(sid=message.sid, status=message.status or "queued")


def _twilio_status(sid):
    client = _twilio_client()
    try:
        message = client.messages(sid).fetch()
    except Exception as exc:  # noqa: BLE001
        raise _translate_twilio_exception(exc) from exc
    return message.status or "", str(message.error_code or ""), message.error_message or ""


# --------------------------------------------------------------------------
# Public functions used by the views
# --------------------------------------------------------------------------
SENDERS = {"textbee": _textbee_send, "semaphore": _semaphore_send, "twilio": _twilio_send}
STATUS_CHECKERS = {"textbee": _textbee_status, "semaphore": _semaphore_status, "twilio": _twilio_status}


def send_sms(to, body):
    """Submit an SMS to the configured provider. Returns SmsResult or raises SmsError."""
    backend = get_backend()
    if backend == "console":
        logger.info("[console SMS] to=%s body=%r", to, body)
        return SmsResult(sid="CONSOLE-" + uuid.uuid4().hex[:24], status="queued")
    sender = SENDERS.get(backend)
    if sender is None:
        raise SmsConfigurationError(
            f"Unknown SMS_BACKEND '{backend}'. Use textbee, semaphore, twilio or console.", code="config"
        )
    try:
        result = sender(to, body)
    except SmsError as exc:
        logger.warning("SMS to %s via %s failed: code=%s", to, backend, exc.code)
        raise
    logger.info("SMS to %s submitted via %s: id=%s status=%s", to, backend, result.sid, result.status)
    return result


def fetch_status(sid, backend=None):
    """Ask the provider for the latest status. Returns (status, error_code, error_message)."""
    backend = backend or get_backend()
    if backend == "console" or sid.startswith("CONSOLE-"):
        return "queued", "", ""  # console messages are never really delivered
    checker = STATUS_CHECKERS.get(backend)
    if checker is None:
        raise SmsConfigurationError(f"Cannot check status for provider '{backend}'.", code="config")
    return checker(sid)
