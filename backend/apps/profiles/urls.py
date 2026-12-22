from django.urls import path

from apps.profiles import views

app_name = "profiles"

urlpatterns = [
    path("profil/", views.my_profile, name="me"),
    path("profil/partner/", views.partner_profile, name="partner"),
    path("willkommen/", views.onboarding, name="onboarding"),
    path("willkommen/erinnern/", views.onboarding_remind, name="onboarding_remind"),
]
