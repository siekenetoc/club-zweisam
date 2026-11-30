from django.urls import path

from apps.playbook import views

app_name = "playbook"

urlpatterns = [
    path("", views.index, name="index"),
    path("start/<int:challenge_id>/", views.start, name="start"),
    path("planen/<int:challenge_id>/", views.plan, name="plan"),
    path("plan/<int:pk>/<str:decision>/", views.respond_plan_view, name="respond_plan"),
    path("plan/<int:pk>/absagen/", views.cancel_plan_view, name="cancel_plan"),
    path("plan/<int:pk>/starten/", views.start_plan_view, name="start_plan"),
    path("fluesterpost/", views.missions, name="missions"),
    path("fluesterpost/<int:pk>/antworten/", views.mission_respond, name="mission_respond"),
    path("fluesterpost/<int:pk>/erledigen/", views.mission_complete, name="mission_complete"),
    path("lauf/<int:pk>/", views.run_detail, name="run"),
    path("lauf/<int:pk>/bestaetigen/", views.confirm, name="confirm"),
    path("lauf/<int:pk>/abbrechen/", views.abort, name="abort"),
    path("opt-in/", views.opt_in, name="opt_in"),
    path("opt-out/", views.opt_out, name="opt_out"),
]
