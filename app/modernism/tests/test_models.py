"""Tests for model behaviour: names, slugs and constraints."""

import pytest
from django.db import IntegrityError
from mia_buildings.tests.factories import BuildingImageFactory
from mia_facts.tests.factories import CityFactory, FactImageFactory, PhotographerFactory
from mia_general.tests.factories import ToDoItemFactory
from mia_people.tests.factories import (
    ArchitectFactory,
    DeveloperFactory,
    ProfessorFactory,
)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "factory", [ArchitectFactory, DeveloperFactory, ProfessorFactory]
)
def test_person_name(factory):
    assert str(factory(first_name="Lilly", last_name="Reich")) == "Lilly Reich"
    assert str(factory(first_name="", last_name="Studio X")) == "Studio X"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "factory", [ArchitectFactory, DeveloperFactory, ProfessorFactory]
)
def test_person_full_name_is_unique(factory):
    factory(first_name="Lilly", last_name="Reich")

    with pytest.raises(IntegrityError):
        factory(first_name="Lilly", last_name="Reich")


@pytest.mark.django_db
def test_person_slug_without_first_name():
    assert ArchitectFactory(first_name="", last_name="Studio X").slug == "studio-x"


@pytest.mark.django_db
def test_photographer_name():
    assert (
        str(PhotographerFactory(first_name="Lucia", last_name="Moholy"))
        == "Lucia Moholy"
    )
    assert str(PhotographerFactory(first_name="", last_name="Agency")) == "Agency"


@pytest.mark.django_db
def test_todo_name_shows_its_city():
    assert (
        str(ToDoItemFactory(title="Visit", city=CityFactory(name="Zlin")))
        == "Visit (Zlin)"
    )
    assert str(ToDoItemFactory(title="Visit", city=None)) == "Visit (None)"


@pytest.mark.django_db
def test_fact_image_name_falls_back_to_the_pk():
    image = FactImageFactory(title="")

    assert str(image) == str(image.pk)


@pytest.mark.django_db
def test_building_image_preview():
    image = BuildingImageFactory()

    assert image.image_preview().startswith("<img src=")
    assert image.image_preview().endswith(".150x150_q85_crop.jpg />")
    assert BuildingImageFactory(image=None).image_preview() == "(No image)"


@pytest.mark.django_db
def test_building_images_are_ordered_by_image_order():
    second = BuildingImageFactory(image_order=2)
    first = BuildingImageFactory(image_order=1)

    from mia_buildings.models import BuildingImage

    assert list(BuildingImage.objects.all()) == [first, second]
