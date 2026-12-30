from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from mia_facts.models import City
from modernism.settings import production
from storages.backends.s3boto3 import S3Boto3Storage

from mia_buildings.models import BuildingImage
from mia_buildings.tests.test_bulkupload_images import generate_test_image_file


@pytest.fixture
def bucket(settings):
    """Use the S3 storage with the production settings, but without network access."""
    settings.STORAGES = {
        "default": {"BACKEND": production.DEFAULT_FILE_STORAGE},
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        },
    }
    settings.AWS_STORAGE_BUCKET_NAME = "test-bucket"
    settings.AWS_S3_FILE_OVERWRITE = production.AWS_S3_FILE_OVERWRITE

    files = {}

    def save(self, name, content):
        content.seek(0)
        files[name] = content.read()
        return name

    with (
        patch.object(S3Boto3Storage, "exists", lambda self, name: name in files),
        patch.object(S3Boto3Storage, "_save", save),
    ):
        yield files


@pytest.fixture
def generate_thumbnails():
    with patch("mia_buildings.signals.generate_thumbnails_for_image") as mock:
        yield mock


@pytest.mark.django_db
def test_bulk_upload_keeps_images_with_the_same_name(admin_client, bucket):
    bucket["original_images/same.jpg"] = b"existing image"
    city = City.objects.create(name="Graz")

    response = admin_client.post(
        reverse("admin:bulkupload-images"),
        data={
            "building_working_title": "Test Building",
            "name_for_images": "Test Images",
            "city": str(city.id),
            "multiple_images": [
                generate_test_image_file("same.jpg"),
                generate_test_image_file("same.jpg"),
            ],
        },
    )

    assert response.status_code == 302
    names = set(BuildingImage.objects.values_list("image", flat=True))
    assert len(names) == 2
    assert "original_images/same.jpg" not in names
    assert set(bucket) == names | {"original_images/same.jpg"}
    assert bucket["original_images/same.jpg"] == b"existing image"


@pytest.mark.django_db
def test_replacing_an_image_regenerates_its_thumbnails(bucket, generate_thumbnails):
    created = timezone.now()
    image = BuildingImage.objects.create(
        image=SimpleUploadedFile("same.jpg", b"old"), thumbnails_created=created
    )
    old_name = image.image.name
    generate_thumbnails.assert_not_called()

    image.image = SimpleUploadedFile("same.jpg", b"new")
    image.save()

    assert image.image.name != old_name
    assert bucket[old_name] == b"old"
    assert bucket[image.image.name] == b"new"
    generate_thumbnails.assert_called_once()
    image.refresh_from_db()
    assert image.thumbnails_created > created


@pytest.mark.django_db
def test_saving_without_a_new_image_keeps_the_thumbnails(bucket, generate_thumbnails):
    created = timezone.now()
    image = BuildingImage.objects.create(
        image=SimpleUploadedFile("same.jpg", b"old"), thumbnails_created=created
    )

    image.title = "New title"
    image.save()

    generate_thumbnails.assert_not_called()
    image.refresh_from_db()
    assert image.thumbnails_created == created
