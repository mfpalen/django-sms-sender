from django.db import models


class Contact(models.Model):
    """A saved recipient (additional feature: contact management)."""

    name = models.CharField(max_length=100)
    phone_number = models.CharField(max_length=20, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.phone_number})"


class SmsMessage(models.Model):
    """One sending attempt (additional feature: history + status tracking)."""

    # Our own high-level result of the attempt.
    STATUS_SUBMITTED = "submitted"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_SUBMITTED, "Submitted to provider"),
        (STATUS_FAILED, "Failed"),
    ]

    # Provider statuses that mean the message reached the handset / failed.
    DELIVERED_STATUSES = {"delivered", "read"}
    FINAL_FAILURE_STATUSES = {"failed", "undelivered", "canceled"}

    recipient = models.CharField(max_length=20)
    body = models.TextField()
    contact = models.ForeignKey(Contact, null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    backend = models.CharField(max_length=20, default="console")
    # Values returned by the provider.
    provider_sid = models.CharField(max_length=64, blank=True)
    provider_status = models.CharField(max_length=30, blank=True)
    error_code = models.CharField(max_length=20, blank=True)
    error_message = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.recipient} - {self.get_status_display()}"

    @property
    def is_delivered(self):
        return self.provider_status in self.DELIVERED_STATUSES

    @property
    def delivery_label(self):
        """Human-readable status that never claims delivery unless verified."""
        if self.status == self.STATUS_FAILED:
            return "Failed (not sent)"
        if self.is_delivered:
            return "Delivered (confirmed by provider)"
        if self.provider_status in self.FINAL_FAILURE_STATUSES:
            return f"Not delivered ({self.provider_status})"
        if self.provider_status:
            return f"Submitted, awaiting delivery ({self.provider_status})"
        return "Submitted, delivery not yet confirmed"

    @property
    def badge_class(self):
        if self.status == self.STATUS_FAILED or self.provider_status in self.FINAL_FAILURE_STATUSES:
            return "danger"
        if self.is_delivered:
            return "success"
        return "warning"
