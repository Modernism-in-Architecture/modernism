"""Characterization tests for /api/v1/architects/: they pin the current response format."""

import datetime

import pytest
from mia_buildings.tests.factories import BuildingFactory, BuildingImageFactory
from mia_facts.tests.factories import CityFactory, CountryFactory
from mia_people.tests.factories import ArchitectFactory

DETAIL_KEYS = {
    "id",
    "lastName",
    "firstName",
    "birthDay",
    "birthPlace",
    "birthCountry",
    "deathDay",
    "deathPlace",
    "deathCountry",
    "description",
    "descriptionMarkdown",
    "relatedBuildings",
    "absoluteURL",
}
RELATED_BUILDING_KEYS = {
    "id",
    "name",
    "yearOfConstruction",
    "city",
    "country",
    "latitude",
    "longitude",
    "architects",
    "feedImage",
}


@pytest.mark.django_db
def test_list_returns_published_architects_ordered_by_last_name(api_client):
    zuse = ArchitectFactory(is_published=True, first_name="Konrad", last_name="Zuse")
    aalto = ArchitectFactory(is_published=True, first_name="Alvar", last_name="Aalto")
    ArchitectFactory(is_published=False, last_name="Hidden")

    response = api_client.get("/api/v1/architects/")

    assert response.status_code == 200
    assert response.json() == {
        "data": [
            {"id": aalto.pk, "lastName": "Aalto", "firstName": "Alvar"},
            {"id": zuse.pk, "lastName": "Zuse", "firstName": "Konrad"},
        ]
    }


@pytest.mark.django_db
def test_list_shows_architects_published_after_the_first_request(api_client):
    ArchitectFactory(is_published=True)
    assert len(api_client.get("/api/v1/architects/").json()["data"]) == 1

    ArchitectFactory(is_published=True)

    assert len(api_client.get("/api/v1/architects/").json()["data"]) == 2


@pytest.mark.django_db
def test_detail_format(api_client):
    birth_place = CityFactory(name="Dessau", country=CountryFactory(name="Germany"))
    death_place = CityFactory(name="Boston", country=CountryFactory(name="USA"))
    architect = ArchitectFactory(
        is_published=True,
        first_name="Walter",
        last_name="Gropius",
        slug="walter-gropius",
        birthday=datetime.date(1883, 5, 18),
        day_of_death=datetime.date(1969, 7, 5),
        birth_place=birth_place,
        death_place=death_place,
        description="<p>Founder of the <em>Bauhaus</em>.</p>",
    )

    response = api_client.get(f"/api/v1/architects/{architect.pk}/")

    assert response.status_code == 200
    assert response.json() == {
        "data": {
            "id": architect.pk,
            "lastName": "Gropius",
            "firstName": "Walter",
            "birthDay": "1883-05-18",
            "birthPlace": "Dessau",
            "birthCountry": "Germany",
            "deathDay": "1969-07-05",
            "deathPlace": "Boston",
            "deathCountry": "USA",
            "description": "<p>Founder of the <em>Bauhaus</em>.</p>",
            "descriptionMarkdown": "Founder of the *Bauhaus*.\n",
            "relatedBuildings": [],
            "absoluteURL": "https://testserver/people/architects/walter-gropius/",
        }
    }


@pytest.mark.django_db
def test_detail_with_unknown_dates_and_places_returns_empty_strings(api_client):
    architect = ArchitectFactory(is_published=True)

    data = api_client.get(f"/api/v1/architects/{architect.pk}/").json()["data"]

    assert set(data) == DETAIL_KEYS
    for key in [
        "birthDay",
        "birthPlace",
        "birthCountry",
        "deathDay",
        "deathPlace",
        "deathCountry",
    ]:
        assert data[key] == "", key


@pytest.mark.django_db
def test_detail_lists_published_related_buildings(api_client):
    architect = ArchitectFactory(is_published=True)
    published = BuildingFactory(is_published=True, name="Bauhaus Dessau")
    published.architects.add(architect)
    BuildingFactory(is_published=False).architects.add(architect)
    BuildingFactory(is_published=True)  # by someone else
    feed = BuildingImageFactory(
        building=published, is_feed_image=True, is_published=True
    )

    related = api_client.get(f"/api/v1/architects/{architect.pk}/").json()["data"][
        "relatedBuildings"
    ]

    assert [b["id"] for b in related] == [published.pk]
    assert set(related[0]) == RELATED_BUILDING_KEYS
    assert related[0]["name"] == "Bauhaus Dessau"
    assert related[0]["architects"] == [
        {
            "id": architect.pk,
            "lastName": architect.last_name,
            "firstName": architect.first_name,
        }
    ]
    assert related[0]["feedImage"].endswith(
        f"/thumbs/{feed.image.name.split('/')[-1]}.350x350_q85_crop.jpg"
    )


@pytest.mark.django_db
def test_detail_related_buildings_also_use_unpublished_feed_images(api_client):
    """Unlike the building endpoints, the related buildings do not filter feed images by is_published."""
    architect = ArchitectFactory(is_published=True)
    building = BuildingFactory(is_published=True)
    building.architects.add(architect)
    BuildingImageFactory(building=building, is_feed_image=True, is_published=False)

    related = api_client.get(f"/api/v1/architects/{architect.pk}/").json()["data"][
        "relatedBuildings"
    ]

    # Unpublished images get no precreated thumbnails, so the URL is generated on the fly;
    # without a request in the nested serializer's context that fails and gives "".
    assert related[0]["feedImage"] == ""


@pytest.mark.django_db
@pytest.mark.parametrize("published", [False, None])
def test_detail_of_unpublished_or_unknown_architect_is_404(api_client, published):
    pk = ArchitectFactory(is_published=False).pk if published is False else 999999

    response = api_client.get(f"/api/v1/architects/{pk}/")

    assert response.status_code == 404
    assert response.json() == {"detail": "Architect not found"}
