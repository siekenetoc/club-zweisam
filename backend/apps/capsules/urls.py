from django.urls import path

from apps.capsules import views

app_name = "capsules"

urlpatterns = [
    path("", views.index, name="index"),
    path("neu/", views.create, name="create"),
    path("<int:pk>/oeffnen/", views.open_capsule_view, name="open"),
    path("<int:pk>/widerrufen/", views.revoke, name="revoke"),
    path("<int:pk>/loeschen/", views.delete, name="delete"),
]
