import pytest
from django.urls import reverse

from apps.accounts.models import User
from apps.clubroom.models import Membership
from apps.clubroom.permissions import OWNER
from apps.clubroom.services import create_clubroom
from apps.gallery.models import Album, GalleryImage

pytestmark = pytest.mark.django_db


def make_gallery():
    anna = User.objects.create_user(
        username="anna", email="anna@example.com", password="sehr-geheim-1234"
    )
    bea = User.objects.create_user(
        username="bea", email="bea@example.com", password="sehr-geheim-1234"
    )
    clubroom = create_clubroom(user=anna, name="Galerie", safe_word="Anker")
    Membership.objects.create(clubroom=clubroom, user=bea, role=OWNER)
    own_album = Album.objects.create(clubroom=clubroom, title="Annas Album", created_by=anna)
    partner_album = Album.objects.create(clubroom=clubroom, title="Beas Album", created_by=bea)
    own_image = GalleryImage.objects.create(
        album=own_album,
        image="gallery/own.webp",
        thumb="gallery/thumbs/own.webp",
        uploaded_by=anna,
        caption="Unser Tag",
    )
    partner_image = GalleryImage.objects.create(
        album=partner_album,
        image="gallery/partner.webp",
        thumb="gallery/thumbs/partner.webp",
        uploaded_by=bea,
        caption="Beas Blick",
    )
    return clubroom, anna, bea, own_album, partner_album, own_image, partner_image


def test_gallery_shows_album_owner_and_lightbox_data(client):
    clubroom, anna, bea, own_album, partner_album, own_image, partner_image = make_gallery()
    client.force_login(anna)
    response = client.get(reverse("gallery:index"))
    body = response.content.decode()
    assert response.status_code == 200
    assert "Dein Album" in body
    assert f"Von {bea.display_label}" in body
    assert 'x-data="galleryLightbox()"' in body
    assert "data-gallery-album" in body
    assert f'data-lightbox-key="{own_image.pk}"' in body
    assert f'data-lightbox-key="{partner_image.pk}"' in body
    assert "Alle Bilder" in body
    assert "− Seite" in body
    assert "data-lightbox-close" in body
