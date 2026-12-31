"""Tests for the management commands create_thumbnails and update_seo_title."""

from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from mia_buildings.models import BuildingImage
from mia_buildings.tests.factories import BuildingFactory, BuildingImageFactory
from mia_facts.tests.factories import CityFactory
from mia_people.tests.factories import ArchitectFactory


def run(command, *args):
    out = StringIO()
    call_command(command, *args, stdout=out)
    return out.getvalue()


# --- create_thumbnails ------------------------------------------------------------


@pytest.mark.django_db
def test_create_thumbnails_processes_published_images_without_thumbnails():
    todo, done, unpublished = BuildingImageFactory.create_batch(3)
    BuildingImage.objects.filter(pk__in=[todo.pk, unpublished.pk]).update(
        thumbnails_created=None
    )
    BuildingImage.objects.filter(pk=unpublished.pk).update(is_published=False)
    before = BuildingImage.objects.get(pk=done.pk).thumbnails_created

    with patch(
        "commands.management.commands.create_thumbnails.generate_thumbnails_for_image"
    ) as generate:
        output = run("create_thumbnails")

    generate.assert_called_once()
    assert generate.call_args.args[0] == todo.image
    assert BuildingImage.objects.get(pk=todo.pk).thumbnails_created is not None
    assert BuildingImage.objects.get(pk=done.pk).thumbnails_created == before
    assert BuildingImage.objects.get(pk=unpublished.pk).thumbnails_created is None
    assert f"Processing image '{todo.title}'..." in output
    assert f"{todo.title}... DONE" in output
    assert "FINISHED" in output


# --- update_seo_title -------------------------------------------------------------


def seo_title(building):
    building.refresh_from_db()
    return building.seo_title


@pytest.mark.django_db
def test_seo_title_with_one_architect():
    building = BuildingFactory(
        is_published=True, name="Bauhaus", city=CityFactory(name="Dessau")
    )
    building.architects.add(ArchitectFactory(first_name="Walter", last_name="Gropius"))

    output = run("update_seo_title")

    assert seo_title(building) == "Bauhaus in Dessau by Walter Gropius"
    assert f"{building.pk}: Bauhaus in Dessau by Walter Gropius" in output
    assert "Filled 1 empty SEO title(s)." in output


@pytest.mark.django_db
@pytest.mark.parametrize("number_of_architects", [2, 3])
def test_seo_title_with_several_architects_names_the_first_et_al(number_of_architects):
    building = BuildingFactory(
        is_published=True, name="Weissenhof", city=CityFactory(name="Stuttgart")
    )
    first = ArchitectFactory(first_name="Ludwig", last_name="Mies")
    building.architects.add(first)
    for _ in range(number_of_architects - 1):
        building.architects.add(ArchitectFactory())

    run("update_seo_title")

    assert seo_title(building) == "Weissenhof in Stuttgart by Ludwig Mies et al."


@pytest.mark.django_db
def test_seo_title_without_architect():
    building = BuildingFactory(
        is_published=True, name="Villa", city=CityFactory(name="Brno")
    )

    run("update_seo_title")

    assert seo_title(building) == "Villa in Brno"


@pytest.mark.django_db
def test_seo_title_of_architect_without_first_name():
    building = BuildingFactory(
        is_published=True, name="Villa", city=CityFactory(name="Brno")
    )
    building.architects.add(ArchitectFactory(first_name="", last_name="Studio X"))

    run("update_seo_title")

    assert seo_title(building) == "Villa in Brno by Studio X"


@pytest.mark.django_db
def test_seo_title_without_city():
    building = BuildingFactory(is_published=True, name="Villa", city=None)
    building.architects.add(ArchitectFactory(first_name="Adolf", last_name="Loos"))

    run("update_seo_title")

    assert seo_title(building) == "Villa by Adolf Loos"


@pytest.mark.django_db
def test_seo_title_truncates_long_names_to_58_characters():
    building = BuildingFactory(
        is_published=True, name="A" * 80, city=CityFactory(name="Zlin")
    )

    run("update_seo_title")

    title = seo_title(building)
    assert title == "A" * 50 + "... in Zlin"
    assert len(title) == 61  # 58 + "..."


@pytest.mark.django_db
def test_seo_title_keeps_existing_titles():
    building = BuildingFactory(is_published=True, seo_title="Written by hand")
    building.architects.add(ArchitectFactory())

    output = run("update_seo_title")

    assert seo_title(building) == "Written by hand"
    assert "Filled 0 empty SEO title(s)." in output


@pytest.mark.django_db
def test_seo_title_ignores_unpublished_buildings():
    building = BuildingFactory(is_published=False, seo_title="")

    run("update_seo_title")

    assert seo_title(building) == ""
