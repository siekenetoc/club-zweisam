from django.urls import path

from apps.waitlist import views

app_name = "waitlist"

urlpatterns = [
    path("", views.index, name="index"),
    path("bestaetigen/<str:token>/", views.confirm, name="confirm"),
    path("abmelden/<str:token>/", views.unsubscribe, name="unsubscribe"),
    path("gesendet/", views.sent, name="sent"),
    path("bestaetigt/", views.confirmed, name="confirmed"),
    path("abgemeldet/", views.unsubscribed, name="unsubscribed"),
]
