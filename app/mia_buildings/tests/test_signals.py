"""Tests for the signals of buildings and images: thumbnails and completing ToDos on publish."""

from unittest.mock import patch

import pytest
from mia_general.tests.factories import ToDoItemFactory

from mia_buildings.models import BuildingImage
from mia_buildings.tests.factories import BuildingFactory, BuildingImageFactory


@pytest.fixture
def generate_thumbnails():
    with patch("mia_buildings.signals.generate_thumbnails_for_image") as mock:
        yield mock


@pytest.mark.django_db
@pytest.mark.parametrize("is_feed_image", [True, False])
def test_saving_a_published_image_creates_its_thumbnails_once(
    generate_thumbnails, is_feed_image
):
    image = BuildingImageFactory(is_published=True, is_feed_image=is_feed_image)

    generate_thumbnails.assert_called_once_with(image.image, is_feed_image)
    image.refresh_from_db()
    assert image.thumbnails_created is not None

    image.title = "Changed"
    image.save()
    generate_thumbnails.assert_called_once()


@pytest.mark.django_db
def test_unpublished_images_get_no_thumbnails_until_they_are_published(
    generate_thumbnails,
):
    image = BuildingImageFactory(is_published=False)
    generate_thumbnails.assert_not_called()
    assert BuildingImage.objects.get(pk=image.pk).thumbnails_created is None

    image.is_published = True
    image.save()

    generate_thumbnails.assert_called_once()


@pytest.mark.django_db
def test_thumbnails_are_really_written_for_published_feed_images(_media_root):
    import os

    image = BuildingImageFactory(is_published=True, is_feed_image=True)

    directory, filename = os.path.split(image.image.path)
    thumbs = sorted(
        f
        for f in os.listdir(os.path.join(directory, "thumbs"))
        if f.startswith(filename)
    )
    assert thumbs == sorted(
        f"{filename}{suffix}"
        for suffix in [
            ".1200x0_q60.jpg",  # mobile
            ".1300x700_q85.jpg",  # large
            ".350x350_q85_crop.jpg",  # feed
            ".150x150_q85_crop.jpg",  # preview
            ".500x500_q85_crop.jpg",  # square
        ]
    )


@pytest.mark.django_db
def test_publishing_an_unpublished_building_completes_the_todos_of_its_images():
    todo, other_todo = ToDoItemFactory.create_batch(2)
    building = BuildingFactory(is_published=False)
    BuildingImageFactory(building=building, todo_item=todo)
    BuildingImageFactory(todo_item=other_todo)

    building.is_published = True
    building.save()

    todo.refresh_from_db()
    other_todo.refresh_from_db()
    assert todo.is_completed
    assert not other_todo.is_completed


@pytest.mark.django_db
def test_saving_an_already_published_building_leaves_todos_open():
    building = BuildingFactory(is_published=True)
    todo = ToDoItemFactory()
    BuildingImageFactory(building=building, todo_item=todo)

    building.name = "Renamed"
    building.save()

    todo.refresh_from_db()
    assert not todo.is_completed


@pytest.mark.django_db
def test_unpublishing_a_building_leaves_todos_open():
    building = BuildingFactory(is_published=True)
    todo = ToDoItemFactory()
    BuildingImageFactory(building=building, todo_item=todo)

    building.is_published = False
    building.save()

    todo.refresh_from_db()
    assert not todo.is_completed


@pytest.mark.django_db
def test_building_slug_is_kept_when_the_name_changes():
    building = BuildingFactory(name="Old name")

    building.name = "New name"
    building.save()

    assert building.slug == "old-name"


@pytest.mark.django_db
def test_bulk_updates_skip_the_signals(generate_thumbnails):
    image = BuildingImageFactory(is_published=False)

    BuildingImage.objects.filter(pk=image.pk).update(
        is_published=True, thumbnails_created=None
    )

    generate_thumbnails.assert_not_called()
    assert BuildingImage.objects.get(pk=image.pk).thumbnails_created is None
