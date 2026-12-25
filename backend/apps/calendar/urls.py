from django.urls import path
from django.views.generic import RedirectView

from apps.calendar import views

app_name = "calendar"

urlpatterns = [
    path("", views.index, name="index"),
    path("eintrag/<int:pk>/loeschen/", views.delete_entry, name="delete"),
    path("eintrag/<int:pk>/erledigt/", views.toggle_task, name="toggle_task"),
    path("abo/erneuern/", views.regenerate_feed, name="regenerate_feed"),
    path("feed/<str:token>.ics", views.feed, name="feed"),
    path("ueberraschungen/", views.surprises, name="surprises"),
    path("ueberraschungen/live/", views.surprises_live, name="surprises_live"),
    path(
        "ueberraschungen/ankuendigung/live/",
        views.surprise_announcement_live,
        name="surprise_announcement_live",
    ),
    path("ueberraschungen/tuer/<int:pk>/", views.open_surprise_door, name="surprise_open"),
    path(
        "ueberraschungen/tuer/<int:pk>/ueberspringen/",
        views.skip_surprise_door,
        name="surprise_skip",
    ),
    path("ueberraschungen/pause/", views.surprise_pause, name="surprise_pause"),
    path(
        "adventskalender/",
        RedirectView.as_view(pattern_name="calendar:surprises", permanent=False),
        name="advent",
    ),
    path(
        "adventskalender/tuer/<int:pk>/",
        RedirectView.as_view(pattern_name="calendar:surprises", permanent=False),
        name="advent_open",
    ),
]
