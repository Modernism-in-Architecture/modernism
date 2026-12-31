"""Tests for the public building pages: /buildings/ (list, search, filter) and /buildings/<slug>/."""

import json
from datetime import timedelta

import pytest
from django.utils import timezone
from mia_facts.models import Source
from mia_facts.tests.factories import (
    CityFactory,
    CountryFactory,
    FactFactory,
    SourceFactory,
)
from mia_people.tests.factories import ArchitectFactory, DeveloperFactory

from mia_buildings.models import Building
from mia_buildings.tests.factories import (
    AccessTypeFactory,
    BuildingFactory,
    BuildingImageFactory,
    BuildingTypeFactory,
    ConstructionTypeFactory,
    DetailFactory,
    FacadeFactory,
    PositionFactory,
    RoofFactory,
    WindowFactory,
)


def names(response):
    return [b.name for b in response.context["buildings"]]


# --- list -------------------------------------------------------------------------


@pytest.mark.django_db
def test_list_shows_only_published_buildings_newest_first(client):
    older = BuildingFactory(is_published=True, name="Older")
    BuildingFactory(is_published=True, name="Newer")
    BuildingFactory(is_published=False, name="Draft")
    Building.objects.filter(pk=older.pk).update(
        created=timezone.now() - timedelta(days=1)
    )

    response = client.get("/buildings/")

    assert response.status_code == 200
    assert response.templates[0].name == "mia_buildings/building_index.html"
    assert names(response) == ["Newer", "Older"]
    assert "Draft" not in response.content.decode()


@pytest.mark.django_db
def test_list_renders_eight_buildings_per_page_and_loads_more_via_ajax(client):
    buildings = BuildingFactory.create_batch(10, is_published=True)
    for building in buildings:
        BuildingImageFactory(building=building, is_feed_image=True)

    first_page = client.get("/buildings/").content.decode()
    more = client.get("/buildings/?page=2", HTTP_X_REQUESTED_WITH="XMLHttpRequest")

    assert first_page.count('class="card has-text-left') == 8
    assert more.templates[0].name == "mia_buildings/building_list.html"
    assert more.content.decode().count('class="card has-text-left') == 2


@pytest.mark.django_db
def test_list_shows_the_feed_image_of_a_building(client):
    building = BuildingFactory(is_published=True)
    feed = BuildingImageFactory(building=building, is_feed_image=True)

    html = client.get("/buildings/").content.decode()

    assert f"{feed.image.name}.350x350_q85_crop.jpg" in html.replace("/thumbs/", "/")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "query",
    ["Bauhaus", "Gropius", "Dessau", "Germany", "Klee", "workshops"],
)
def test_list_search_finds_buildings_by_name_people_place_and_text(client, query):
    city = CityFactory(name="Dessau", country=CountryFactory(name="Germany"))
    building = BuildingFactory(
        is_published=True,
        name="Bauhaus",
        city=city,
        description="<p>The workshops.</p>",
    )
    building.architects.add(ArchitectFactory(last_name="Gropius"))
    building.developers.add(DeveloperFactory(last_name="Klee"))
    BuildingFactory(is_published=True, name="Something else")
    BuildingFactory(is_published=False, name="Bauhaus draft")

    response = client.get(f"/buildings/?q={query}")

    assert names(response) == ["Bauhaus"]
    assert response.context["search_term"] == query


@pytest.mark.django_db
def test_list_filter_by_architect_is_remembered_in_the_session(client):
    architect = ArchitectFactory()
    BuildingFactory(is_published=True, name="By the architect").architects.add(
        architect
    )
    BuildingFactory(is_published=True, name="By someone else")

    filtered = client.post("/buildings/", {"architects": [architect.pk]})
    later = client.get("/buildings/")

    assert names(filtered) == ["By the architect"]
    assert names(later) == ["By the architect"]
    assert later.context["form"].cleaned_data["architects"].get() == architect


@pytest.mark.django_db
def test_list_filter_is_reset_by_posting_an_empty_filter(client):
    architect = ArchitectFactory()
    BuildingFactory(is_published=True, name="By the architect").architects.add(
        architect
    )
    BuildingFactory(is_published=True, name="By someone else")
    client.post("/buildings/", {"architects": [architect.pk]})

    client.post("/buildings/", {})

    assert sorted(names(client.get("/buildings/"))) == [
        "By someone else",
        "By the architect",
    ]


@pytest.mark.django_db
def test_list_filters_combine(client):
    country = CountryFactory(name="Czechia")
    zlin = CityFactory(name="Zlin", country=country)
    corner = PositionFactory(name="Corner")
    housing = BuildingTypeFactory(name="Housing")
    match = BuildingFactory(
        is_published=True,
        name="Match",
        city=zlin,
        year_of_construction="1931",
        protected_monument=True,
        storey=3,
    )
    match.positions.add(corner)
    match.building_types.add(housing)
    other_year = BuildingFactory(
        is_published=True,
        name="Other year",
        city=zlin,
        year_of_construction="1932",
        protected_monument=True,
        storey=3,
    )
    other_year.positions.add(corner)
    other_year.building_types.add(housing)
    BuildingFactory(is_published=True, name="Elsewhere", year_of_construction="1931")

    response = client.post(
        "/buildings/",
        {
            "countries": [country.pk],
            "cities": [zlin.pk],
            "positions": [corner.pk],
            "building_types": [housing.pk],
            "years": ["1931"],
            "protected_monument": "True",
            "storey": "3",
        },
    )

    assert names(response) == ["Match"]


FEATURE_FILTERS = [
    ("architects", ArchitectFactory),
    ("developers", DeveloperFactory),
    ("positions", PositionFactory),
    ("details", DetailFactory),
    ("windows", WindowFactory),
    ("roofs", RoofFactory),
    ("facades", FacadeFactory),
    ("construction_types", ConstructionTypeFactory),
    ("building_types", BuildingTypeFactory),
]


@pytest.mark.django_db
@pytest.mark.parametrize("relation, factory", FEATURE_FILTERS)
def test_list_filter_by_feature_or_person(client, relation, factory):
    value, only_unpublished = factory(), factory()
    getattr(BuildingFactory(is_published=True, name="Match"), relation).add(value)
    getattr(BuildingFactory(is_published=True, name="Other"), relation).add(factory())
    getattr(BuildingFactory(is_published=False), relation).add(only_unpublished)
    BuildingFactory(is_published=True, name="Without")

    match = client.post("/buildings/", {relation: [value.pk]})
    no_match = client.post("/buildings/", {relation: [only_unpublished.pk]})

    assert names(match) == ["Match"]
    assert names(no_match) == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    "field", ["countries", "cities", "years", "storey", "protected_monument"]
)
def test_list_filter_by_place_year_storey_and_monument(client, field):
    match = BuildingFactory(
        is_published=True,
        name="Match",
        year_of_construction="1929",
        storey=2,
        protected_monument=True,
    )
    BuildingFactory(
        is_published=True,
        name="Other",
        year_of_construction="1930",
        storey=9,
        protected_monument=False,
    )
    value = {
        "countries": [match.city.country.pk],
        "cities": [match.city.pk],
        "years": ["1929"],
        "storey": "2",
        "protected_monument": "True",
    }[field]

    assert names(client.post("/buildings/", {field: value})) == ["Match"]


@pytest.mark.django_db
def test_list_filter_with_a_value_not_offered_shows_all_buildings(client):
    """Current behaviour: the form offers only values in use; any other value makes the form
    invalid, and then the list is shown unfiltered."""
    BuildingFactory(is_published=True, name="A")
    BuildingFactory(is_published=True, name="B")
    architect_without_buildings = ArchitectFactory()

    response = client.post(
        "/buildings/", {"architects": [architect_without_buildings.pk]}
    )

    assert sorted(names(response)) == ["A", "B"]
    assert not response.context.get("form") or response.context["form"].errors


@pytest.mark.django_db
def test_list_filter_without_match_is_empty(client):
    architect = ArchitectFactory()
    BuildingFactory(is_published=False).architects.add(architect)
    BuildingFactory(is_published=True)

    response = client.post("/buildings/", {"architects": [architect.pk]})

    assert names(response) == []


@pytest.mark.django_db
def test_list_filter_form_offers_only_values_in_use(client):
    used = ArchitectFactory(last_name="Used")
    ArchitectFactory(last_name="Unused")
    BuildingFactory(
        is_published=True, year_of_construction="1929", storey=4
    ).architects.add(used)
    BuildingFactory(is_published=True, year_of_construction="1929")

    form = client.get("/buildings/").context["form"]

    assert [a.last_name for a in form.fields["architects"].queryset] == ["Used"]
    assert form.fields["years"].choices == [("1929", "1929")]
    assert form.fields["storey"].choices == [("", "---------"), (4, 4)]


@pytest.mark.django_db
def test_list_filter_by_access_type(client):
    access = AccessTypeFactory()
    BuildingFactory(is_published=True, name="With access", access_type=access)
    BuildingFactory(is_published=True, name="Without")

    response = client.post("/buildings/", {"access_types": access.pk})

    assert names(response) == ["With access"]


# --- details ----------------------------------------------------------------------


@pytest.mark.django_db
def test_details_page_shows_a_published_building(client):
    city = CityFactory(name="Brno", country=CountryFactory(name="Czechia"))
    building = BuildingFactory(is_published=True, name="Villa Tugendhat", city=city)
    feed = BuildingImageFactory(building=building, is_feed_image=True)
    gallery = BuildingImageFactory(building=building)
    BuildingImageFactory(building=building, is_published=False)

    response = client.get(f"/buildings/{building.slug}/")

    assert response.status_code == 200
    assert response.templates[0].name == "mia_buildings/building_details.html"
    assert response.context["building"] == building
    assert set(response.context["building"].gallery_images) == {feed, gallery}
    assert response.context["building"].feed_images == [feed]
    assert "Villa Tugendhat" in response.content.decode()


@pytest.mark.django_db
def test_details_slug_is_built_from_the_name(client):
    building = BuildingFactory(is_published=True, name="Baťa Skyscraper No. 21")

    assert building.slug == "bata-skyscraper-no-21"
    assert client.get("/buildings/bata-skyscraper-no-21/").status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("slug", ["draft", "does-not-exist"])
def test_details_of_unpublished_or_unknown_building_is_404(client, slug):
    BuildingFactory(is_published=False, name="Draft")

    response = client.get(f"/buildings/{slug}/")

    assert response.status_code == 404
    assert response.templates[0].name == "404.html"


@pytest.mark.django_db
def test_details_lists_published_buildings_of_the_same_city_for_the_map(client):
    city = CityFactory()
    building = BuildingFactory(is_published=True, city=city, address="Main street 1")
    neighbour = BuildingFactory(is_published=True, city=city)
    BuildingFactory(is_published=False, city=city)
    BuildingFactory(is_published=True)

    response = client.get(f"/buildings/{building.slug}/")

    same_city = json.loads(response.context["buildings_of_same_city"])
    assert sorted(b["pk"] for b in same_city) == sorted([building.pk, neighbour.pk])
    assert set(same_city[0]["fields"]) == {
        "latitude",
        "longitude",
        "slug",
        "name",
        "address",
    }


@pytest.mark.django_db
def test_details_links_facts_about_city_and_country(client):
    country = CountryFactory(name="Austria")
    city = CityFactory(name="Vienna", country=country)
    building = BuildingFactory(is_published=True, city=city)
    city_fact = FactFactory(title="Vienna", is_published=True)
    country_fact = FactFactory(title="Austria", is_published=True)

    response = client.get(f"/buildings/{building.slug}/")

    assert response.context["city_fact"] == city_fact
    assert response.context["country_fact"] == country_fact
    assert '<a href="/facts/vienna/"' in response.content.decode()


@pytest.mark.django_db
def test_details_splits_sources_into_websites_and_literature(client):
    building = BuildingFactory(is_published=True)
    website = SourceFactory(source_type=Source.SourceType.WEBSITE)
    book = SourceFactory(source_type=Source.SourceType.BOOK)
    journal = SourceFactory(source_type=Source.SourceType.JOURNAL)
    building.sources.add(website, book, journal)

    response = client.get(f"/buildings/{building.slug}/")

    assert list(response.context["source_urls"]) == [website]
    assert set(response.context["source_books"]) == {book, journal}


@pytest.mark.django_db
def test_details_of_building_without_city_is_shown(client):
    building = BuildingFactory(is_published=True, city=None)
    BuildingFactory(is_published=True, city=None)  # not "of the same city"

    response = client.get(f"/buildings/{building.slug}/")

    assert response.status_code == 200
    assert response.context["city_fact"] is None
    assert response.context["country_fact"] is None
    assert [
        b["pk"] for b in json.loads(response.context["buildings_of_same_city"])
    ] == [building.pk]


@pytest.mark.django_db
def test_details_of_building_whose_city_has_no_country_is_shown(client):
    building = BuildingFactory(is_published=True, city=CityFactory(country=None))

    response = client.get(f"/buildings/{building.slug}/")

    assert response.status_code == 200
    assert response.context["country_fact"] is None
