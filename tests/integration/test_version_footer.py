import pytest
from django.test import override_settings
from django.urls import reverse

pytestmark = pytest.mark.django_db


@override_settings(APP_VERSION="9.9.9", GIT_COMMIT="abc1234", SITE_ENV="test")
def test_footer_shows_version_commit_and_environment(client):
    response = client.get(reverse("clubroom:home"))
    assert response.status_code == 200
    html = response.content.decode()
    assert "v9.9.9" in html
    assert "abc1234" in html
    assert "· test" in html
    assert 'data-app-version="9.9.9"' in html
    assert 'data-app-commit="abc1234"' in html
    assert 'data-app-environment="test"' in html


@override_settings(APP_VERSION="9.9.9", GIT_COMMIT="", SITE_ENV="test")
def test_footer_remains_valid_without_commit(client):
    response = client.get(reverse("clubroom:home"))
    assert response.status_code == 200
    html = response.content.decode()
    assert "v9.9.9" in html
    assert "· test" in html
    assert 'data-app-commit=""' in html
    assert " ·  · " not in html
