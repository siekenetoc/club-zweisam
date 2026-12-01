from django.urls import path

from apps.content_studio import views

app_name = "content_studio"

urlpatterns = [
    path("", views.index, name="index"),
    path("generate/", views.generate, name="generate"),
    path("draft/<int:pk>/", views.draft_detail, name="draft"),
    path("bulk/", views.bulk, name="bulk"),
]
