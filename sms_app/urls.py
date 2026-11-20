from django.urls import path

from . import views

app_name = "sms_app"

urlpatterns = [
    path("", views.send_sms_view, name="send"),
    path("history/", views.history_view, name="history"),
    path("history/<int:pk>/refresh/", views.refresh_status_view, name="refresh_status"),
    path("contacts/", views.contacts_view, name="contacts"),
    path("contacts/<int:pk>/delete/", views.delete_contact_view, name="delete_contact"),
]
