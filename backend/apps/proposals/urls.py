from django.urls import path

from apps.proposals import views

app_name = "proposals"

urlpatterns = [
    path("live/<str:target>/", views.live, name="live"),
    path("vorschlagen/<str:target>/", views.create, name="create"),
    path("<int:pk>/entscheiden/<str:decision>/", views.decide, name="decide"),
    path("<int:pk>/wieder-oeffnen/", views.reopen, name="reopen"),
]
