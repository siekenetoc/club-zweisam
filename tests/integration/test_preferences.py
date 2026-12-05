import pytest
from django.db import connection
from django.urls import reverse

from apps.accounts.models import User
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.clubroom.services import create_clubroom
from apps.preferences.models import (
    POLARITY_DISLIKE,
    POLARITY_LIKE,
    PreferenceAnswer,
    PreferenceQuestion,
)

pytestmark = pytest.mark.django_db


def make_room():
    anna = User.objects.create_user(
        username="anna", email="anna@example.com", password="sehr-geheim-1234"
    )
    bea = User.objects.create_user(
        username="bea", email="bea@example.com", password="sehr-geheim-1234"
    )
    clubroom = create_clubroom(user=anna, name="Unser Raum", safe_word="Anker")
    Membership.objects.create(clubroom=clubroom, user=bea, role=OWNER)
    return clubroom, anna, bea


def test_preference_answer_is_encrypted_and_shown_to_partner(client):
    clubroom, anna, bea = make_room()
    client.force_login(anna)
    response = client.get(reverse("preferences:index"))
    assert response.status_code == 200
    assert response.context["progress"]["total"] == 24
    question = PreferenceQuestion.objects.filter(polarity=POLARITY_LIKE).first()

    response = client.post(
        reverse("preferences:answer"),
        {"question_id": question.pk, "answer": "ein Auto auf Reserve"},
    )
    assert response.status_code == 302
    answer = PreferenceAnswer.objects.get(clubroom=clubroom, user=anna, question=question)
    assert answer.answer == "ein Auto auf Reserve"
    assert answer.polarity == question.polarity
    with connection.cursor() as cursor:
        cursor.execute("SELECT answer FROM preferences_preferenceanswer WHERE id = %s", [answer.pk])
        assert "Auto auf Reserve" not in cursor.fetchone()[0]

    client.force_login(bea)
    response = client.get(reverse("lounge:index"))
    spotlight = response.context["preference_spotlight"]
    assert spotlight is not None
    assert spotlight["headline"] == "Was anna an einem ganz normalen Tag besonders mag"
    assert "ein Auto auf Reserve" in response.content.decode()
    response = client.get(reverse("lounge:index"))
    assert response.context["preference_spotlight"]["id"] == spotlight["id"]


def test_dislike_phrase_and_no_self_spotlight(client):
    clubroom, anna, bea = make_room()
    question = PreferenceQuestion.objects.filter(polarity=POLARITY_DISLIKE).first()
    PreferenceAnswer.objects.create(
        clubroom=clubroom,
        user=anna,
        question=question,
        polarity=POLARITY_DISLIKE,
        answer="laute Überraschungen",
    )
    client.force_login(anna)
    response = client.get(reverse("lounge:index"))
    assert response.context["preference_spotlight"] is None
    assert "laute Überraschungen" not in response.content.decode()

    client.force_login(bea)
    response = client.get(reverse("lounge:index"))
    body = response.content.decode()
    assert "Was anna auf keinen Fall mag" in body
    assert "„laute Überraschungen“" in body
    assert response.context["preference_spotlight"]["question"] == question


def test_plan_change_spotlight_is_grammatically_complete(client):
    clubroom, anna, bea = make_room()
    question = PreferenceQuestion.objects.get(key="dislike-planung")
    PreferenceAnswer.objects.create(
        clubroom=clubroom,
        user=anna,
        question=question,
        polarity=POLARITY_DISLIKE,
        answer="Alles",
    )
    client.force_login(bea)
    response = client.get(reverse("lounge:index"))
    body = response.content.decode()
    assert "Was anna nicht mag, wenn sich Pläne ändern" in body
    assert "„Alles“" in body
    assert "Zufällig aus den Vorlieben deines Gegenübers." in body
