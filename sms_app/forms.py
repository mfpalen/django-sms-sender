import re

from django import forms
from django.conf import settings

from .models import Contact

# Twilio supports up to 1600 characters (it splits long texts into segments).
MAX_MESSAGE_LENGTH = 1600
E164_PATTERN = re.compile(r"^\+[1-9]\d{7,14}$")


def normalize_phone_number(value):
    """Clean a phone number and convert it to E.164 format (+639171234567).

    Accepts spaces, dashes, dots and brackets. A local number that starts with
    0 (e.g. 09171234567) is converted using SMS_DEFAULT_COUNTRY_CODE.
    Raises forms.ValidationError if the result is not a valid E.164 number.
    """
    raw = (value or "").strip()
    if not raw:
        raise forms.ValidationError("Please enter the recipient's phone number.")

    cleaned = re.sub(r"[\s\-().]", "", raw)
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
    elif cleaned.startswith("0"):
        cleaned = "+" + settings.SMS_DEFAULT_COUNTRY_CODE + cleaned[1:]
    elif not cleaned.startswith("+") and cleaned.isdigit():
        cleaned = "+" + cleaned

    if not E164_PATTERN.match(cleaned):
        raise forms.ValidationError(
            "Enter a valid phone number in international format, e.g. +639171234567 "
            "(digits only after the +, 8 to 15 digits)."
        )
    return cleaned


class SmsForm(forms.Form):
    contact = forms.ModelChoiceField(
        queryset=Contact.objects.all(),
        required=False,
        empty_label="-- Type a number below or pick a saved contact --",
        label="Saved contact (optional)",
        widget=forms.Select(attrs={"class": "form-select", "id": "id_contact"}),
    )
    phone_number = forms.CharField(
        label="Recipient phone number",
        required=False,  # checked in clean() so a saved contact can be used instead
        max_length=25,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "+639171234567",
                "autocomplete": "tel",
                "inputmode": "tel",
            }
        ),
        help_text="International format (E.164). Local numbers like 09171234567 are converted automatically.",
    )
    message = forms.CharField(
        label="Message",
        required=True,
        max_length=MAX_MESSAGE_LENGTH,
        error_messages={"required": "The message cannot be empty."},
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 5,
                "placeholder": "Type your message here...",
                "maxlength": MAX_MESSAGE_LENGTH,
                "id": "id_message",
            }
        ),
    )

    def clean_message(self):
        message = self.cleaned_data.get("message", "")
        if not message.strip():
            raise forms.ValidationError("The message cannot be empty or only spaces.")
        return message.strip()

    def clean(self):
        cleaned = super().clean()
        contact = cleaned.get("contact")
        phone = cleaned.get("phone_number", "")
        if phone and phone.strip():
            try:
                cleaned["phone_number"] = normalize_phone_number(phone)
            except forms.ValidationError as exc:
                self.add_error("phone_number", exc)
        elif contact:
            cleaned["phone_number"] = contact.phone_number
        else:
            self.add_error("phone_number", "Please enter the recipient's phone number or choose a saved contact.")
        return cleaned


class ContactForm(forms.ModelForm):
    class Meta:
        model = Contact
        fields = ["name", "phone_number"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Juan Dela Cruz"}),
            "phone_number": forms.TextInput(attrs={"class": "form-control", "placeholder": "+639171234567"}),
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Please enter a name.")
        return name

    def clean_phone_number(self):
        number = normalize_phone_number(self.cleaned_data.get("phone_number"))
        if Contact.objects.exclude(pk=self.instance.pk).filter(phone_number=number).exists():
            raise forms.ValidationError("A contact with this phone number already exists.")
        return number
