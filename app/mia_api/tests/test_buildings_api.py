"""Characterization tests for /api/v1/buildings/: they pin the current response format.

The app consumes this API, so a changed key or value is a breaking change.
"""

from datetime import timedelta

import pytest
from django.conf import settings
from django.contrib.auth.models import User
from django.utils import timezone
from mia_buildings.models import Building, BuildingImage
from mia_buildings.tests.factories import (
    BuildingFactory,
    BuildingImageFactory,
    BuildingTypeFactory,
)
from mia_facts.tests.factories import CityFactory, CountryFactory
from mia_people.tests.factories import ArchitectFactory
from rest_framework.test import APIClient

LIST_KEYS = {
    "id",
    "name",
    "yearOfConstruction",
    "city",
    "country",
    "latitude",
    "longitude",
    "architects",
    "feedImage",
    "previewImage",
    "buildingType",
}
DETAIL_KEYS = {
    "id",
    "name",
    "yearOfConstruction",
    "city",
    "country",
    "latitude",
    "longitude",
    "architects",
    "feedImage",
    "galleryImages",
    "isProtected",
    "address",
    "zipCode",
    "subtitle",
    "todaysUse",
    "buildingType",
    "history",
    "historyMarkdown",
    "description",
    "descriptionMarkdown",
    "directions",
    "absoluteURL",
}


def thumb_path(image: BuildingImage, alias: str) -> str:
    """The URL the API builds for images whose thumbnails were already created."""
    directory, filename = image.image.name.rsplit("/", 1)
    return f"{settings.MEDIA_URL}{directory}/thumbs/{filename}{settings.THUMBNAIL_PATHS[alias]}"


def published_building(**kwargs) -> Building:
    """A published building with one published feed image, like every building on the site."""
    building = BuildingFactory(is_published=True, **kwargs)
    BuildingImageFactory(building=building, is_feed_image=True, is_published=True)
    return building


# --- authentication -------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url",
    [
        "/api/v1/buildings/",
        "/api/v1/buildings/1/",
        "/api/v1/buildings/count/",
        "/api/v1/architects/",
        "/api/v1/architects/1/",
    ],
)
def test_every_endpoint_requires_authentication(url):
    response = APIClient().get(url)

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Authentication credentials were not provided."
    }


@pytest.mark.django_db
def test_an_invalid_token_is_rejected():
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Token not-a-valid-token")

    response = client.get("/api/v1/buildings/")

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid token."}


@pytest.mark.django_db
def test_a_logged_in_admin_session_is_accepted(admin_client):
    response = admin_client.get("/api/v1/buildings/count/")

    assert response.status_code == 200


@pytest.mark.django_db
def test_the_user_throttle_allows_1000_requests_per_day():
    assert settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] == {"user": "1000/day"}


# --- list -------------------------------------------------------------------------


@pytest.mark.django_db
def test_list_wraps_results_in_data(api_client):
    response = api_client.get("/api/v1/buildings/")

    assert response.status_code == 200
    assert response.json() == {"data": []}


@pytest.mark.django_db
def test_list_returns_only_published_buildings_newest_first(api_client):
    older = published_building()
    newer = published_building()
    BuildingFactory(is_published=False)
    Building.objects.filter(pk=older.pk).update(
        created=timezone.now() - timedelta(days=1)
    )

    data = api_client.get("/api/v1/buildings/").json()["data"]

    assert [b["id"] for b in data] == [newer.pk, older.pk]


@pytest.mark.django_db
def test_list_item_format(api_client):
    country = CountryFactory(name="Germany")
    city = CityFactory(name="Leipzig", country=country)
    building = BuildingFactory(
        is_published=True,
        name="Krochsiedlung",
        year_of_construction="1929",
        city=city,
        latitude="51.3700000000",
        longitude="12.3800000000",
    )
    building.building_types.add(BuildingTypeFactory(name="Housing estate"))
    published = ArchitectFactory(
        is_published=True, first_name="Otto", last_name="Haesler"
    )
    building.architects.add(published, ArchitectFactory(is_published=False))
    feed = BuildingImageFactory(
        building=building, is_feed_image=True, is_published=True
    )
    feed.refresh_from_db()

    data = api_client.get("/api/v1/buildings/").json()["data"]

    assert data == [
        {
            "id": building.pk,
            "name": "Krochsiedlung",
            "yearOfConstruction": "1929",
            "city": "Leipzig",
            "country": "Germany",
            "latitude": 51.37,
            "longitude": 12.38,
            "architects": [
                {"id": published.pk, "lastName": "Haesler", "firstName": "Otto"}
            ],
            "feedImage": thumb_path(feed, "feed"),
            "previewImage": thumb_path(feed, "preview"),
            # The list always says "no type"; only the detail view returns the real type.
            "buildingType": "no type",
        }
    ]
    assert set(data[0]) == LIST_KEYS


@pytest.mark.django_db
def test_list_ignores_unpublished_and_non_feed_images(api_client):
    building = published_building()
    BuildingImageFactory(building=building, is_feed_image=False, is_published=True)
    BuildingImageFactory(building=building, is_feed_image=True, is_published=False)
    feed = building.buildingimage_set.get(is_feed_image=True, is_published=True)

    item = api_client.get("/api/v1/buildings/").json()["data"][0]

    assert item["feedImage"] == thumb_path(feed, "feed")


@pytest.mark.django_db
def test_list_creates_thumbnails_on_the_fly_if_they_are_missing(api_client):
    building = published_building()
    feed = building.buildingimage_set.get()
    BuildingImage.objects.filter(pk=feed.pk).update(thumbnails_created=None)

    item = api_client.get("/api/v1/buildings/").json()["data"][0]

    # Generated thumbnails get an absolute URL; precreated ones a path (see thumb_path).
    assert item["feedImage"] == f"http://testserver{thumb_path(feed, 'feed')}"
    assert item["previewImage"] == f"http://testserver{thumb_path(feed, 'preview')}"


@pytest.mark.django_db
def test_list_of_building_without_coordinates_returns_null(api_client):
    published_building(latitude=None, longitude=None)

    item = api_client.get("/api/v1/buildings/").json()["data"][0]

    assert item["latitude"] is None
    assert item["longitude"] is None


@pytest.mark.django_db
def test_list_survives_a_published_building_without_feed_image(api_client):
    published_building()
    BuildingFactory(is_published=True)

    response = api_client.get("/api/v1/buildings/")

    assert response.status_code == 200
    without_image = response.json()["data"][0]  # newest first
    assert len(response.json()["data"]) == 2
    assert without_image["feedImage"] == ""
    assert without_image["previewImage"] == ""


@pytest.mark.django_db
def test_list_and_detail_of_building_without_city_return_empty_city_and_country(
    api_client,
):
    building = published_building(city=None)

    listed = api_client.get("/api/v1/buildings/").json()["data"][0]
    detail = api_client.get(f"/api/v1/buildings/{building.pk}/").json()["data"]

    for data in (listed, detail):
        assert (data["city"], data["country"]) == ("", "")
    assert set(listed) == LIST_KEYS
    assert set(detail) == DETAIL_KEYS


@pytest.mark.django_db
def test_list_and_detail_of_city_without_country_return_empty_country(api_client):
    building = published_building(city=CityFactory(name="Nowhere", country=None))

    listed = api_client.get("/api/v1/buildings/").json()["data"][0]
    detail = api_client.get(f"/api/v1/buildings/{building.pk}/").json()["data"]

    assert (listed["city"], listed["country"]) == ("Nowhere", "")
    assert (detail["city"], detail["country"]) == ("Nowhere", "")


@pytest.mark.django_db
def test_list_shows_buildings_published_after_the_first_request(api_client):
    published_building()
    assert len(api_client.get("/api/v1/buildings/").json()["data"]) == 1

    published_building()

    assert len(api_client.get("/api/v1/buildings/").json()["data"]) == 2


# --- detail -----------------------------------------------------------------------


@pytest.mark.django_db
def test_detail_format(api_client):
    city = CityFactory(name="Celle", country=CountryFactory(name="Germany"))
    building = BuildingFactory(
        is_published=True,
        name="Siedlung Georgsgarten",
        slug="siedlung-georgsgarten",
        year_of_construction="1926",
        city=city,
        latitude="52.6200000000",
        longitude="10.0800000000",
        protected_monument=True,
        address="Galgenberg",
        zip_code="29221",
        subtitle="Row houses",
        todays_use="Flats",
        history="<p>Planned in <strong>1924</strong>.</p>",
        description='<p>See <a href="https://example.org">here</a>.</p>',
        directions="Bus 2",
    )
    building.building_types.add(BuildingTypeFactory(name="Row houses"))
    feed = BuildingImageFactory(
        building=building, is_feed_image=True, is_published=True
    )
    gallery = BuildingImageFactory(building=building, is_published=True)
    BuildingImageFactory(building=building, is_published=False)
    feed.refresh_from_db()
    gallery.refresh_from_db()

    response = api_client.get(f"/api/v1/buildings/{building.pk}/")

    assert response.status_code == 200
    data = response.json()["data"]
    assert set(data) == DETAIL_KEYS
    assert data["id"] == building.pk
    assert data["name"] == "Siedlung Georgsgarten"
    assert data["yearOfConstruction"] == "1926"
    assert data["city"] == "Celle"
    assert data["country"] == "Germany"
    assert data["latitude"] == 52.62
    assert data["longitude"] == 10.08
    assert data["architects"] == []
    assert data["feedImage"] == thumb_path(feed, "feed")
    assert sorted(data["galleryImages"]) == sorted(
        [thumb_path(feed, "mobile"), thumb_path(gallery, "mobile")]
    )
    assert data["isProtected"] is True
    assert data["address"] == "Galgenberg"
    assert data["zipCode"] == "29221"
    assert data["subtitle"] == "Row houses"
    assert data["todaysUse"] == "Flats"
    assert data["buildingType"] == "Row houses"
    assert data["history"] == "<p>Planned in <strong>1924</strong>.</p>"
    assert data["historyMarkdown"] == "Planned in **1924**.\n"
    assert data["description"] == '<p>See <a href="https://example.org">here</a>.</p>'
    assert data["descriptionMarkdown"] == "See [here](https://example.org).\n"
    assert data["directions"] == "Bus 2"
    assert data["absoluteURL"] == "https://testserver/buildings/siedlung-georgsgarten/"


@pytest.mark.django_db
def test_detail_markdown_keeps_html_entities(api_client):
    """pyhtml2md 1.6.0 leaves &nbsp; and &amp; in the Markdown. Norma decided to keep this for now."""
    building = published_building(
        description="<p>Mebes &amp; Emmerich&nbsp;built it.</p>"
    )

    data = api_client.get(f"/api/v1/buildings/{building.pk}/").json()["data"]

    assert data["descriptionMarkdown"] == "Mebes &amp; Emmerich&nbsp;built it.\n"


@pytest.mark.django_db
def test_detail_without_building_type_returns_empty_string(api_client):
    building = published_building()

    data = api_client.get(f"/api/v1/buildings/{building.pk}/").json()["data"]

    assert data["buildingType"] == ""


@pytest.mark.django_db
def test_detail_of_building_without_feed_image_returns_empty_feed_image(api_client):
    building = BuildingFactory(is_published=True)

    data = api_client.get(f"/api/v1/buildings/{building.pk}/").json()["data"]

    assert data["feedImage"] == ""
    assert data["galleryImages"] == []


@pytest.mark.django_db
@pytest.mark.parametrize("published", [False, None])
def test_detail_of_unpublished_or_unknown_building_is_404(api_client, published):
    pk = BuildingFactory(is_published=False).pk if published is False else 999999

    response = api_client.get(f"/api/v1/buildings/{pk}/")

    assert response.status_code == 404
    assert response.json() == {"detail": "Building not found"}


# --- count ------------------------------------------------------------------------


@pytest.mark.django_db
def test_count_without_since_counts_all_published_buildings(api_client):
    BuildingFactory.create_batch(2, is_published=True)
    BuildingFactory(is_published=False)

    response = api_client.get("/api/v1/buildings/count/")

    assert response.json() == {"count": 2}


@pytest.mark.django_db
def test_count_since_without_timezone_uses_the_default_timezone(api_client):
    building = BuildingFactory(is_published=True)
    since = building.created.astimezone(timezone.get_default_timezone()).replace(
        tzinfo=None
    )

    assert api_client.get(
        f"/api/v1/buildings/count/?since={since.isoformat()}"
    ).json() == {"count": 1}
    later = (since + timedelta(seconds=1)).isoformat()
    assert api_client.get(f"/api/v1/buildings/count/?since={later}").json() == {
        "count": 0
    }


@pytest.mark.django_db
def test_count_with_invalid_since_returns_400(api_client):
    response = api_client.get("/api/v1/buildings/count/?since=yesterday-ish")

    assert response.status_code == 400
    assert response.json() == {
        "error": "Invalid date format. Use 2024-12-25T22:34:26.365+01:00"
    }


@pytest.mark.django_db
def test_count_is_available_for_staff_without_token():
    staff = User.objects.create_user("staff", password="pw", is_staff=True)
    client = APIClient()
    client.force_authenticate(staff)

    assert client.get("/api/v1/buildings/count/").status_code == 200
