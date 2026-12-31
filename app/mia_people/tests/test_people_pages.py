"""Tests for the public pages of architects and developers."""

import pytest
from mia_buildings.tests.factories import BuildingFactory, BuildingImageFactory
from mia_facts.models import Source
from mia_facts.tests.factories import SourceFactory

from mia_people.tests.factories import ArchitectFactory, DeveloperFactory

PEOPLE = [
    pytest.param(ArchitectFactory, "architects", "architects", id="architects"),
    pytest.param(DeveloperFactory, "developers", "developers", id="developers"),
]


def last_names(response):
    return [p.last_name for p in response.context["persons"]]


@pytest.mark.django_db
@pytest.mark.parametrize("factory, url, relation", PEOPLE)
def test_list_shows_published_people_ordered_by_last_name(
    client, factory, url, relation
):
    factory(is_published=True, last_name="Mies")
    factory(is_published=True, last_name="Aalto")
    factory(is_published=False, last_name="Draft")

    response = client.get(f"/people/{url}/")

    assert response.status_code == 200
    assert last_names(response) == ["Aalto", "Mies"]
    assert response.context["last_name_alphabet"] == ["A", "M"]


@pytest.mark.django_db
@pytest.mark.parametrize("factory, url, relation", PEOPLE)
def test_list_filters_by_first_letter(client, factory, url, relation):
    factory(is_published=True, last_name="Mies")
    factory(is_published=True, last_name="Aalto")

    response = client.get(f"/people/{url}/?letter=M")

    assert last_names(response) == ["Mies"]
    assert response.context["filter_tag"] == "M"
    # The alphabet always shows all letters.
    assert response.context["last_name_alphabet"] == ["A", "M"]


@pytest.mark.django_db
@pytest.mark.parametrize("factory, url, relation", PEOPLE)
@pytest.mark.parametrize("query", ["Ludwig", "Rohe", "Barcelona"])
def test_list_search_finds_names_and_description(client, factory, url, relation, query):
    factory(
        is_published=True,
        first_name="Ludwig",
        last_name="Rohe",
        description="<p>Barcelona Pavilion</p>",
    )
    factory(is_published=True, last_name="Other")

    response = client.get(f"/people/{url}/?q={query}")

    assert last_names(response) == ["Rohe"]
    assert response.context["search_term"] == query


@pytest.mark.django_db
@pytest.mark.parametrize("factory, url, relation", PEOPLE)
def test_details_show_the_person_with_published_buildings(
    client, factory, url, relation
):
    person = factory(is_published=True, first_name="Bruno", last_name="Taut")
    building = BuildingFactory(is_published=True, name="Hufeisensiedlung")
    getattr(building, relation).add(person)
    feed = BuildingImageFactory(building=building, is_feed_image=True)
    BuildingFactory(is_published=False, name="Draft building").__getattribute__(
        relation
    ).add(person)
    website = SourceFactory(source_type=Source.SourceType.WEBSITE)
    book = SourceFactory(source_type=Source.SourceType.BOOK)
    person.sources.add(website, book)

    response = client.get(f"/people/{url}/{person.slug}/")

    assert response.status_code == 200
    assert response.context["person"] == person
    assert list(response.context["related_buildings"]) == [building]
    assert response.context["related_buildings"][0].feed_images == [feed]
    assert list(response.context["source_urls"]) == [website]
    assert list(response.context["source_books"]) == [book]
    html = response.content.decode()
    assert "Bruno Taut" in html
    assert "Hufeisensiedlung" in html
    assert "Draft building" not in html


@pytest.mark.django_db
@pytest.mark.parametrize("factory, url, relation", PEOPLE)
def test_details_slug_is_built_from_first_and_last_name(client, factory, url, relation):
    person = factory(is_published=True, first_name="Jože", last_name="Plečnik")

    assert person.slug == "joze-plecnik"
    assert client.get(f"/people/{url}/joze-plecnik/").status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("factory, url, relation", PEOPLE)
def test_details_of_unknown_person_is_404(client, factory, url, relation):
    response = client.get(f"/people/{url}/nobody/")

    assert response.status_code == 404
    assert response.templates[0].name == "404.html"


@pytest.mark.django_db
@pytest.mark.parametrize("factory, url, relation", PEOPLE)
def test_details_of_unpublished_person_is_404(client, factory, url, relation):
    person = factory(is_published=False)

    response = client.get(f"/people/{url}/{person.slug}/")

    assert response.status_code == 404
    assert response.templates[0].name == "404.html"
