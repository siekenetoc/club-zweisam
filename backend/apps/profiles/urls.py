from django.urls import path

from apps.profiles import views

app_name = "profiles"

urlpatterns = [
    path("profil/", views.my_profile, name="me"),
    path("profil/partner/", views.partner_profile, name="partner"),
    path("profil/status/live/", views.profile_status_live, name="profile_status_live"),
    path("willkommen/", views.onboarding, name="onboarding"),
    path(
        "willkommen/fahrplan/live/",
        views.onboarding_fahrplan_live,
        name="onboarding_fahrplan_live",
    ),
    path("willkommen/erinnern/", views.onboarding_remind, name="onboarding_remind"),
]
