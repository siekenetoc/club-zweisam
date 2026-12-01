from django.urls import path

from apps.deep_talk import views

app_name = "deep_talk"

urlpatterns = [
    path("", views.index, name="index"),
    path("live/", views.index_live, name="index_live"),
    path("planen/", views.plan, name="plan"),
    path("start/", views.start_with_accompanists, name="start_with_accompanists"),
    path("start/<str:mode>/", views.start, name="start"),
    path("einladung/<int:pk>/", views.invitation_detail, name="invitation"),
    path("einladung/<int:pk>/live/", views.invitation_live, name="invitation_live"),
    path("einladung/<int:pk>/antwort/", views.respond_invitation, name="respond_invitation"),
    path("einladung/<int:pk>/absagen/", views.cancel_invitation_view, name="cancel_invitation"),
    path("einladung/<int:pk>/oeffnen/", views.open_invitation_view, name="open_invitation"),
    path("<int:pk>/", views.session_detail, name="session"),
    path("<int:pk>/live/status/", views.session_state_live, name="state_live"),
    path("<int:pk>/live/inhalt/", views.session_content_live, name="content_live"),
    path("<int:pk>/frage/<int:prompt_id>/", views.toggle_prompt_view, name="toggle_prompt"),
    path("<int:pk>/timeout/", views.timeout, name="timeout"),
    path("<int:pk>/weiter/", views.resume, name="resume"),
    path("<int:pk>/beenden/", views.end, name="end"),
    path("<int:pk>/ablehnen/", views.decline_session_view, name="decline_session"),
    path("<int:pk>/notiz/", views.add_note_view, name="note_add"),
    path("<int:pk>/notiz/<int:note_id>/bearbeiten/", views.update_note_view, name="note_update"),
    path("<int:pk>/notiz/<int:note_id>/loeschen/", views.delete_note_view, name="note_delete"),
]
