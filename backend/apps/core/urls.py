from django.urls import path

from apps.core import live_views

app_name = "core"

urlpatterns = [
    path("header/", live_views.header_live, name="header_live"),
]
