from django.urls import path

from apps.gratitude import views

app_name = "gratitude"

urlpatterns = [
    path("", views.index, name="index"),
]
