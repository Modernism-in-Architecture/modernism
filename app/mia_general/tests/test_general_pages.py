"""Tests for the general pages, the sitemap and the error page."""

import json
from xml.etree import ElementTree

import pytest
from mia_buildings.tests.factories import BuildingFactory
from mia_facts.tests.factories import FactFactory, PhotographerFactory
from mia_people.tests.factories import (
    ArchitectFactory,
    DeveloperFactory,
    ProfessorFactory,
)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url, template",
    [
        ("/", "mia_general/index.html"),
        ("/about/", "mia_general/about.html"),
        ("/intro/", "mia_general/intro.html"),
        ("/legal-info/", "mia_general/legal.html"),
        ("/privacy-policy/", "mia_general/privacy.html"),
        ("/map/", "mia_general/map.html"),
    ],
)
def test_general_pages_render(client, url, template):
    response = client.get(url)

    assert response.status_code == 200
    assert response.templates[0].name == template


@pytest.mark.django_db
def test_start_page_counts_published_buildings_and_people(client):
    BuildingFactory.create_batch(3, is_published=True)
    BuildingFactory(is_published=False)
    ArchitectFactory.create_batch(2, is_published=True)
    ArchitectFactory(is_published=False)
    DeveloperFactory(is_published=True)
    DeveloperFactory(is_published=False)

    context = client.get("/").context

    assert context["num_of_buildings"] == 3
    assert context["num_of_architects"] == 2
    assert context["num_of_developers"] == 1


@pytest.mark.django_db
def test_about_page_lists_photographers_except_the_team(client):
    PhotographerFactory(last_name="Zander")
    PhotographerFactory(last_name="Adler")
    PhotographerFactory(last_name="Driske")
    PhotographerFactory(last_name="Dietze")

    photographers = client.get("/about/").context["photographers"]

    assert [p.last_name for p in photographers] == ["Adler", "Zander"]


@pytest.mark.django_db
def test_map_contains_published_buildings_with_coordinates(client):
    building = BuildingFactory(
        is_published=True,
        name="On the map",
        latitude="51.000000",
        longitude="12.500000",
        address="Street 1",
    )
    BuildingFactory(is_published=False)

    data = json.loads(client.get("/map/").context["buildings"])

    assert data == [
        {
            "model": "mia_buildings.building",
            "pk": building.pk,
            "fields": {
                "name": "On the map",
                "address": "Street 1",
                "latitude": "51.00000000000000000000",
                "longitude": "12.50000000000000000000",
                "slug": building.slug,
            },
        }
    ]


def sitemap_urls(client):
    response = client.get("/sitemap.xml")
    assert response.status_code == 200
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    return {
        loc.text
        for loc in ElementTree.fromstring(response.content).findall("s:url/s:loc", ns)
    }


@pytest.mark.django_db
def test_sitemap_lists_static_pages_and_published_content(client):
    building = BuildingFactory(is_published=True)
    architect = ArchitectFactory(is_published=True)
    developer = DeveloperFactory(is_published=True)
    fact = FactFactory(is_published=True)
    BuildingFactory(is_published=False, name="Draft")
    ArchitectFactory(is_published=False, last_name="Draft")

    urls = sitemap_urls(client)

    host = "http://testserver"  # without django.contrib.sites, the host of the request
    assert urls == {
        f"{host}/",
        f"{host}/about/",
        f"{host}/intro/",
        f"{host}/buildings/{building.slug}/",
        f"{host}/people/architects/{architect.slug}/",
        f"{host}/people/developers/{developer.slug}/",
        f"{host}/facts/{fact.slug}/",
    }


@pytest.mark.django_db
def test_sitemap_leaves_out_professors_because_they_have_no_page(client):
    professor = ProfessorFactory(is_published=True)

    urls = sitemap_urls(client)

    assert not any(professor.slug in url for url in urls)


@pytest.mark.django_db
def test_unknown_url_shows_the_404_page(client):
    response = client.get("/does/not/exist/")

    assert response.status_code == 404
    assert "404.html" in [t.name for t in response.templates]
