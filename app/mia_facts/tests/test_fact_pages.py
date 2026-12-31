"""Tests for the public fact pages: /facts/ and /facts/<slug>/."""

import pytest

from mia_facts.models import Source
from mia_facts.tests.factories import (
    FactCategoryFactory,
    FactFactory,
    FactImageFactory,
    SourceFactory,
)


def titles(response):
    return sorted(f.title for f in response.context["facts"])


@pytest.mark.django_db
def test_list_shows_published_facts(client):
    FactFactory(is_published=True, title="Bauhaus")
    FactFactory(is_published=False, title="Draft")

    response = client.get("/facts/")

    assert response.status_code == 200
    assert titles(response) == ["Bauhaus"]


@pytest.mark.django_db
def test_list_filters_by_category_prefix(client):
    cities = FactCategoryFactory(name="Cities")
    styles = FactCategoryFactory(name="Styles")
    FactFactory(is_published=True, title="Leipzig").categories.add(cities)
    FactFactory(is_published=True, title="Functionalism").categories.add(styles)

    response = client.get("/facts/?tag=Cit")

    assert titles(response) == ["Leipzig"]
    assert response.context["filter_tag"] == "Cit"


@pytest.mark.django_db
def test_list_offers_only_categories_that_have_facts(client):
    used = FactCategoryFactory(name="Used")
    FactCategoryFactory(name="Unused")
    FactFactory(is_published=True).categories.add(used)

    response = client.get("/facts/")

    assert list(response.context["categories"]) == [used]


@pytest.mark.django_db
@pytest.mark.parametrize("query", ["Weimar", "school"])
def test_list_search_finds_title_and_description(client, query):
    FactFactory(is_published=True, title="Weimar", description="<p>An art school.</p>")
    FactFactory(is_published=True, title="Other")

    response = client.get(f"/facts/?q={query}")

    assert titles(response) == ["Weimar"]


@pytest.mark.django_db
def test_details_show_a_published_fact_with_sources_and_images(client, image_file):
    fact = FactFactory(
        is_published=True, title="Neues Bauen", description="<p>Text</p>"
    )
    website = SourceFactory(source_type=Source.SourceType.WEBSITE)
    journal = SourceFactory(source_type=Source.SourceType.JOURNAL)
    fact.sources.add(website, journal)
    FactImageFactory(fact=fact, image=image_file("fact.jpg"))

    response = client.get("/facts/neues-bauen/")

    assert response.status_code == 200
    assert response.context["fact"] == fact
    assert list(response.context["source_urls"]) == [website]
    assert list(response.context["source_books"]) == [journal]
    assert "fact.jpg.350x350_q85_crop.jpg" in response.content.decode()


@pytest.mark.django_db
def test_slug_is_rebuilt_from_the_title_on_every_save(client):
    fact = FactFactory(is_published=True, title="Old title")
    fact.title = "Brno, Czechia"
    fact.save()

    assert fact.slug == "brno-czechia"
    assert client.get("/facts/old-title/").status_code == 404
    assert client.get("/facts/brno-czechia/").status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("slug", ["draft", "does-not-exist"])
def test_details_of_unpublished_or_unknown_fact_is_404(client, slug):
    FactFactory(is_published=False, title="Draft")

    response = client.get(f"/facts/{slug}/")

    assert response.status_code == 404
    assert response.templates[0].name == "404.html"
