import io

import pytest
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient


@pytest.fixture(autouse=True, scope="session")
def _media_root(tmp_path_factory):
    """Write uploads and thumbnails of all tests to a temporary directory, never to app/media."""
    from django.conf import settings

    media_root = str(tmp_path_factory.mktemp("media"))
    settings.MEDIA_ROOT = media_root
    settings.THUMBNAIL_MEDIA_ROOT = media_root
    yield media_root


def make_image_bytes(color="blue", size=(100, 100)) -> bytes:
    file = io.BytesIO()
    Image.new("RGB", size, color=color).save(file, "JPEG")
    return file.getvalue()


@pytest.fixture
def image_file():
    """Factory for a small, valid uploaded JPEG."""

    def _make(name="test.jpg", color="blue"):
        return SimpleUploadedFile(
            name, make_image_bytes(color), content_type="image/jpeg"
        )

    return _make


@pytest.fixture
def api_user(db):
    return User.objects.create_user(username="api-user", password="api-password")


@pytest.fixture
def api_client(api_user):
    """API client that authenticates with a token, as the API consumers do."""
    token = Token.objects.create(user=api_user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    return client
