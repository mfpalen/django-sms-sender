from django.contrib import admin

from .models import Contact, SmsMessage


@admin.register(SmsMessage)
class SmsMessageAdmin(admin.ModelAdmin):
    list_display = ("recipient", "status", "provider_status", "backend", "created_at")
    list_filter = ("status", "provider_status", "backend")
    search_fields = ("recipient", "body", "provider_sid")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ("name", "phone_number", "created_at")
    search_fields = ("name", "phone_number")
