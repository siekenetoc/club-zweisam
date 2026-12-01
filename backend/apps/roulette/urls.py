from django.urls import path

from apps.roulette import views

app_name = "roulette"

urlpatterns = [
    path("", views.index, name="index"),
    path("start/<int:deck_id>/", views.start, name="start"),
    path("opt-in/<int:deck_id>/", views.opt_in_deck, name="opt_in"),
    path("blind-opt-in/", views.blind_opt_in, name="blind_opt_in"),
    path("runde/<int:pk>/", views.round_detail, name="round"),
    path("runde/<int:pk>/live/", views.round_live, name="round_live"),
    path(
        "runde/<int:round_pk>/antwort/<int:question_id>/",
        views.answer,
        name="answer",
    ),
    path("freigabe/<int:pk>/", views.release, name="release"),
    path("runde/<int:round_pk>/tipp/<int:question_id>/", views.guess, name="guess"),
    path("runde/<int:round_pk>/deal/", views.deal_propose, name="deal_propose"),
    path("deal/<int:pk>/antwort/", views.deal_respond, name="deal_respond"),
    path("deal/<int:pk>/absagen/", views.deal_cancel, name="deal_cancel"),
    path("runde/<int:pk>/beenden/", views.close_round, name="close"),
]
