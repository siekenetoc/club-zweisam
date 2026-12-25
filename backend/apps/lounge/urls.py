from django.urls import path

from apps.lounge import views

app_name = "lounge"

urlpatterns = [
    path("", views.index, name="index"),
    path("barometer/live/", views.barometer_live, name="barometer_live"),
    path("onboarding/live/", views.onboarding_live, name="onboarding_live"),
    path("verlauf/", views.mood_dashboard, name="mood"),
    path("check-in/", views.check_in, name="check_in"),
    path("wochenrueckblick/", views.toggle_review, name="toggle_review"),
    path("safe-mode/", views.safe_mode, name="safe_mode"),
    path("safe-mode/sync/", views.safe_mode_sync, name="safe_mode_sync"),
    path(
        "benachrichtigungen/abonnieren/",
        views.notification_subscription,
        name="notification_subscription",
    ),
]
