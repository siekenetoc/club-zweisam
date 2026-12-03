import pytest
from django.db import connection
from django.urls import reverse

from apps.accounts.gdpr import export_user_data
from apps.accounts.models import User
from apps.clubroom.models import Membership
from apps.clubroom.permissions import GUEST, OWNER
from apps.clubroom.services import create_clubroom
from apps.gratitude.models import GratitudeEntry

pytestmark = pytest.mark.django_db


def make_room():
    anna = User.objects.create_user(
        username="anna", email="anna@example.com", password="sehr-geheim-1234"
    )
    bea = User.objects.create_user(
        username="bea", email="bea@example.com", password="sehr-geheim-1234"
    )
    clubroom = create_clubroom(user=anna, name="Dankbar", safe_word="Anker")
    Membership.objects.create(clubroom=clubroom, user=bea, role=OWNER)
    return clubroom, anna, bea


def formset_payload(texts):
    data = {
        "form-TOTAL_FORMS": str(len(texts)),
        "form-INITIAL_FORMS": "0",
        "form-MIN_NUM_FORMS": "0",
        "form-MAX_NUM_FORMS": "1000",
    }
    for index, text in enumerate(texts):
        data[f"form-{index}-text"] = text
    return data


def test_owner_sees_three_editable_suggestions(client):
    clubroom, anna, bea = make_room()
    client.force_login(anna)
    response = client.get(reverse("gratitude:index"))
    body = response.content.decode()
    assert response.status_code == 200
    assert "Danke, dass du da bist." in body
    assert "Danke für deine Geduld." in body
    assert "Danke für die kleinen Momente." in body
    assert "Weiteres Danke hinzufügen" in body


def test_owner_can_save_suggestions_and_add_more(client):
    clubroom, anna, bea = make_room()
    client.force_login(anna)
    response = client.post(
        reverse("gratitude:index"),
        formset_payload(
            [
                "Danke für deine Zeit.",
                "Danke für dein Zuhören.",
                "Danke für dein Lachen.",
                "Danke für alles.",
            ]
        ),
    )
    assert response.status_code == 302
    assert GratitudeEntry.objects.filter(clubroom=clubroom, author=anna).count() == 4


def test_owner_can_edit_and_delete_own_entry(client):
    clubroom, anna, bea = make_room()
    entry = GratitudeEntry.objects.create(clubroom=clubroom, author=anna, text="Alter Text")
    client.force_login(anna)
    response = client.post(
        reverse("gratitude:index"),
        {
            "form-TOTAL_FORMS": "1",
            "form-INITIAL_FORMS": "1",
            "form-MIN_NUM_FORMS": "0",
            "form-MAX_NUM_FORMS": "1000",
            "form-0-id": str(entry.pk),
            "form-0-text": "Neuer Text",
        },
    )
    assert response.status_code == 302
    entry.refresh_from_db()
    assert entry.text == "Neuer Text"

    response = client.post(
        reverse("gratitude:index"),
        {
            "form-TOTAL_FORMS": "1",
            "form-INITIAL_FORMS": "1",
            "form-MIN_NUM_FORMS": "0",
            "form-MAX_NUM_FORMS": "1000",
            "form-0-id": str(entry.pk),
            "form-0-text": "Neuer Text",
            "form-0-DELETE": "on",
        },
    )
    assert response.status_code == 302
    assert GratitudeEntry.objects.filter(pk=entry.pk).exists() is False


def test_guest_cannot_access_gratitude_module(client):
    clubroom, anna, bea = make_room()
    guest = User.objects.create_user(
        username="gast", email="gast@example.com", password="sehr-geheim-1234"
    )
    Membership.objects.create(clubroom=clubroom, user=guest, role=GUEST)
    client.force_login(guest)
    assert client.get(reverse("gratitude:index")).status_code == 403


def test_lounge_shows_random_partner_gratitude(client):
    clubroom, anna, bea = make_room()
    GratitudeEntry.objects.create(clubroom=clubroom, author=bea, text="Danke für deine Ruhe.")
    client.force_login(anna)
    response = client.get(reverse("lounge:index"))
    body = response.content.decode()
    assert response.status_code == 200
    assert f"{bea.display_label} möchte dir Danke sagen:" in body
    assert "Danke für deine Ruhe." in body
    assert response.context["gratitude_spotlight"]["author"] == bea


def test_lounge_does_not_show_own_gratitude(client):
    clubroom, anna, bea = make_room()
    GratitudeEntry.objects.create(clubroom=clubroom, author=anna, text="Nur mein eigener Text.")
    client.force_login(anna)
    response = client.get(reverse("lounge:index"))
    assert "Nur mein eigener Text." not in response.content.decode()


def test_gratitude_text_is_encrypted_at_rest(client):
    clubroom, anna, bea = make_room()
    entry = GratitudeEntry.objects.create(clubroom=clubroom, author=bea, text="Das ist geheim.")
    with connection.cursor() as cursor:
        cursor.execute("SELECT text FROM gratitude_gratitudeentry WHERE id = %s", [entry.pk])
        stored = cursor.fetchone()[0]
    assert stored.startswith("enc:v1:")
    assert "Das ist geheim." not in stored


def test_gratitude_is_in_gdpr_export(client):
    clubroom, anna, bea = make_room()
    GratitudeEntry.objects.create(clubroom=clubroom, author=anna, text="Danke an mich.")
    data = export_user_data(anna)
    assert data["gratitudes"][0]["text"] == "Danke an mich."


def test_search_finds_gratitude_module(client):
    clubroom, anna, bea = make_room()
    client.force_login(anna)
    response = client.get(reverse("search"), {"q": "danke"})
    body = response.content.decode()
    assert response.status_code == 200
    assert "Danke sagen" in body
    assert "/danke/" in body
