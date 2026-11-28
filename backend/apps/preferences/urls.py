from django.urls import path

from apps.preferences import views

app_name = "preferences"

urlpatterns = [
    path("", views.index, name="index"),
    path("antwort/", views.answer, name="answer"),
]
