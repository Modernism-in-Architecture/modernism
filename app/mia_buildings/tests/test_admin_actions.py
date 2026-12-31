"""Tests for the custom admin features of buildings and images: the image actions (with their
intermediate pages), the bulk upload, saving images and buildings, filters and the dashboard."""

import re
from unittest.mock import patch

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse
from mia_facts.tests.factories import CityFactory, CountryFactory, PhotographerFactory
from mia_general.models import ToDoItem
from mia_general.tests.factories import ToDoItemFactory
from mia_people.tests.factories import ArchitectFactory
from modernism.tests.test_admin_pages import post_data_of

from mia_buildings.models import Building, BuildingImage
from mia_buildings.tests.factories import BuildingFactory, BuildingImageFactory

IMAGE_CHANGELIST = "/admin/mia_buildings/buildingimage/"
BUILDING_CHANGELIST = "/admin/mia_buildings/building/"


def messages_of(response):
    return [str(m) for m in get_messages(response.wsgi_request)]


def run_action(admin_client, action, images):
    """Select images in the changelist and choose an action, as in the browser."""
    return admin_client.post(
        IMAGE_CHANGELIST,
        {"action": action, "_selected_action": [i.pk for i in images]},
    )


def apply_intermediate_form(admin_client, page, **fields):
    """Submit the form of an action's intermediate page with its hidden fields."""
    html = page.content.decode()
    hidden = re.findall(
        r'<input type="hidden" name="(_images|_selected_action|action)" value="([^"]*)"',
        html,
    )
    data = {}
    for name, value in hidden:
        data.setdefault(name, []).append(value)
    return admin_client.post(
        IMAGE_CHANGELIST, {**data, **fields, "apply": "1"}, follow=True
    )


# --- actions --------------------------------------------------------------------


@pytest.mark.django_db
def test_archive_images(admin_client):
    images = BuildingImageFactory.create_batch(2)
    other = BuildingImageFactory()

    response = run_action(admin_client, "archive_image", images)

    assert response.status_code == 302
    assert set(BuildingImage.objects.filter(is_archived=True)) == set(images)
    other.refresh_from_db()
    assert not other.is_archived
    assert messages_of(response) == ["2 images archived."]


@pytest.mark.django_db
def test_add_images_to_building(admin_client):
    images = BuildingImageFactory.create_batch(2)
    building = BuildingFactory(name="Bauhaus")

    page = run_action(admin_client, "add_images_to_building", images)
    assert page.status_code == 200
    assert "admin/add_images_to_building.html" in [t.name for t in page.templates]

    response = apply_intermediate_form(admin_client, page, building=building.pk)

    assert response.status_code == 200
    assert set(building.buildingimage_set.all()) == set(images)
    assert "Bauhaus successfully received 2 gallery images." in messages_of(response)


@pytest.mark.django_db
def test_assign_images_to_an_existing_todo(admin_client):
    images = BuildingImageFactory.create_batch(2)
    todo = ToDoItemFactory(title="Visit Zlin")

    page = run_action(admin_client, "assign_or_create_todoitem", images)
    assert "admin/assign_or_create_todoitem.html" in [t.name for t in page.templates]
    response = apply_intermediate_form(admin_client, page, todo_item=todo.pk)

    assert set(todo.buildingimage_set.all()) == set(images)
    assert ToDoItem.objects.count() == 1
    assert "2 images assigned to ToDoItem 'Visit Zlin'." in messages_of(response)


@pytest.mark.django_db
def test_assign_images_to_a_new_todo(admin_client):
    images = BuildingImageFactory.create_batch(2)
    city = CityFactory(name="Zlin")

    page = run_action(admin_client, "assign_or_create_todoitem", images)
    apply_intermediate_form(
        admin_client,
        page,
        working_title="Bata houses",
        city=city.pk,
        notes="Check names",
    )

    todo = ToDoItem.objects.get()
    assert (todo.title, todo.city, todo.notes, todo.is_completed) == (
        "Bata houses",
        city,
        "Check names",
        False,
    )
    assert set(todo.buildingimage_set.all()) == set(images)


@pytest.mark.django_db
def test_assign_todo_needs_a_todo_or_title_and_city(admin_client):
    images = BuildingImageFactory.create_batch(2)

    page = run_action(admin_client, "assign_or_create_todoitem", images)
    response = apply_intermediate_form(
        admin_client, page, working_title="Title without city"
    )

    assert response.status_code == 200
    assert (
        "Either select an existing ToDoItem or enter a title and city to create one."
        in response.content.decode()
    )
    assert not ToDoItem.objects.exists()
    assert not BuildingImage.objects.filter(todo_item__isnull=False).exists()


@pytest.mark.django_db
def test_assign_photographer(admin_client):
    images = BuildingImageFactory.create_batch(2)
    photographer = PhotographerFactory(first_name="Lucia", last_name="Moholy")

    page = run_action(admin_client, "assign_photographer", images)
    assert "admin/assign_photographer.html" in [t.name for t in page.templates]
    response = apply_intermediate_form(admin_client, page, photographer=photographer.pk)

    assert set(photographer.buildingimage_set.all()) == set(images)
    assert "2 images got a new photographer (Lucia)." in messages_of(response)


# --- saving images and buildings ------------------------------------------------


@pytest.mark.django_db
def test_saving_an_image_tags_it_with_city_and_country_of_its_building(admin_client):
    city = CityFactory(name="Brno", country=CountryFactory(name="Czechia"))
    image = BuildingImageFactory(building=BuildingFactory(city=city))
    url = reverse("admin:mia_buildings_buildingimage_change", args=[image.pk])

    response = admin_client.post(
        url, {**post_data_of(admin_client.get(url)), "_save": "Save"}
    )

    assert response.status_code == 302
    assert set(image.tags.names()) == {"Brno", "Czechia"}


@pytest.mark.django_db
def test_add_a_building_with_an_image_in_the_inline(admin_client, image_file):
    city = CityFactory()
    url = reverse("admin:mia_buildings_building_add")
    data = post_data_of(admin_client.get(url))
    prefix = "buildingimage_set"
    data.update(
        {
            "name": "New building",
            "city": city.pk,
            "is_published": "on",
            f"{prefix}-TOTAL_FORMS": "1",
            f"{prefix}-0-image": image_file("inline.jpg"),
            f"{prefix}-0-image_order": "0",
            f"{prefix}-0-is_published": "on",
            f"{prefix}-0-is_feed_image": "on",
            f"{prefix}-0-title": "Front",
            "_save": "Save",
        }
    )

    response = admin_client.post(url, data)

    assert response.status_code == 302, response.context and response.context.get(
        "errors"
    )
    building = Building.objects.get(name="New building")
    assert building.slug == "new-building"
    image = building.buildingimage_set.get()
    assert (image.title, image.is_feed_image) == ("Front", True)
    assert image.image.name.startswith("original_images/inline")
    assert image.thumbnails_created is not None  # created by the post_save signal


@pytest.mark.django_db
def test_building_form_rejects_unclean_markup_and_offers_the_cleaned_text(admin_client):
    building = BuildingFactory()
    url = reverse("admin:mia_buildings_building_change", args=[building.pk])
    data = post_data_of(admin_client.get(url))
    data.update({"description": '<p style="color:red">Text</p>', "_save": "Save"})

    response = admin_client.post(url, data)

    assert response.status_code == 200
    form = response.context["adminform"].form
    assert form.errors["description"] == [
        "Your text markup in description needed to be cleaned. Please review, correct if "
        "necessary, and save again."
    ]
    assert form.data["description"] == "<p>Text</p>"
    building.refresh_from_db()
    assert building.description == ""


@pytest.mark.django_db
def test_publishing_a_building_in_the_admin_completes_its_todos(admin_client):
    todo = ToDoItemFactory()
    building = BuildingFactory(is_published=False)
    BuildingImageFactory(building=building, todo_item=todo)
    url = reverse("admin:mia_buildings_building_change", args=[building.pk])
    data = post_data_of(admin_client.get(url))

    admin_client.post(url, {**data, "is_published": "on", "_save": "Save"})

    todo.refresh_from_db()
    assert todo.is_completed


# --- bulk upload ------------------------------------------------------------------


@pytest.mark.django_db
def test_bulk_upload_page_renders(admin_client):
    response = admin_client.get(reverse("admin:bulkupload-images"))

    assert response.status_code == 200
    assert "admin/bulkupload_images.html" in [t.name for t in response.templates]


@pytest.mark.django_db
def test_bulk_upload_requires_login(client):
    response = client.get(reverse("admin:bulkupload-images"))

    assert response.status_code == 302
    assert response.url.startswith("/admin/login/")


@pytest.mark.django_db
def test_bulk_upload_into_an_existing_todo(admin_client, image_file):
    todo = ToDoItemFactory()
    photographer = PhotographerFactory()

    response = admin_client.post(
        reverse("admin:bulkupload-images"),
        {
            "building_working_title": "ignored",
            "name_for_images": "Zlin",
            "city": CityFactory().pk,
            "photographer": photographer.pk,
            "todo_item": todo.pk,
            "multiple_images": [image_file("a.jpg"), image_file("b.jpg")],
        },
    )

    assert response.status_code == 302
    assert response.url == IMAGE_CHANGELIST
    assert ToDoItem.objects.count() == 1
    images = todo.buildingimage_set.order_by("title")
    assert [i.title for i in images] == ["Zlin - 0", "Zlin - 1"]
    assert all(i.photographer == photographer for i in images)
    assert all(i.building is None for i in images)
    assert messages_of(response) == [
        "Upload of 2 pics finished successfully. We love new images for MIA <3"
    ]


@pytest.mark.django_db
def test_bulk_upload_does_not_create_thumbnails(admin_client, image_file):
    """bulk_create skips the post_save signal, so the images have no thumbnails yet."""
    admin_client.post(
        reverse("admin:bulkupload-images"),
        {
            "building_working_title": "Title",
            "name_for_images": "Img",
            "city": CityFactory().pk,
            "multiple_images": [image_file("a.jpg")],
        },
    )

    assert BuildingImage.objects.get().thumbnails_created is None


@pytest.mark.django_db
def test_bulk_upload_with_invalid_form_shows_the_errors_and_keeps_the_input(
    admin_client, image_file
):
    response = admin_client.post(
        reverse("admin:bulkupload-images"),
        {
            "building_working_title": "Bata houses",
            "name_for_images": "Img",
            "notes": "Check names",
            "multiple_images": [image_file("a.jpg")],
        },
    )

    assert response.status_code == 200
    assert response.context["form"].errors == {"city": ["This field is required."]}
    html = response.content.decode()
    assert "This field is required." in html
    assert "Bata houses" in html
    assert "Check names" in html
    assert not ToDoItem.objects.exists()
    assert not BuildingImage.objects.exists()


@pytest.mark.django_db
def test_bulk_upload_without_images_is_rejected(admin_client):
    response = admin_client.post(
        reverse("admin:bulkupload-images"),
        {
            "building_working_title": "Title",
            "name_for_images": "Img",
            "city": CityFactory().pk,
        },
    )

    assert response.status_code == 200
    assert response.context["form"].errors == {
        "multiple_images": ["This field is required."]
    }
    assert not ToDoItem.objects.exists()


# --- changelist filters -----------------------------------------------------------


def changelist_objects(response):
    return set(response.context["cl"].queryset)


@pytest.mark.django_db
def test_building_changelist_filters_by_city_and_country(admin_client):
    germany = CountryFactory()
    leipzig = CityFactory(country=germany)
    in_leipzig = BuildingFactory(city=leipzig)
    in_germany = BuildingFactory(city=CityFactory(country=germany))
    BuildingFactory()

    by_city = admin_client.get(f"{BUILDING_CHANGELIST}?city_id={leipzig.pk}")
    by_country = admin_client.get(f"{BUILDING_CHANGELIST}?country_id={germany.pk}")

    assert changelist_objects(by_city) == {in_leipzig}
    assert changelist_objects(by_country) == {in_leipzig, in_germany}


@pytest.mark.django_db
def test_image_changelist_filters_by_building_and_state(admin_client):
    with_building = BuildingImageFactory(building=BuildingFactory())
    without = BuildingImageFactory()
    archived = BuildingImageFactory(is_archived=True, is_published=False)

    assert changelist_objects(
        admin_client.get(f"{IMAGE_CHANGELIST}?building__isnull=1")
    ) == {
        without,
        archived,
    }
    assert changelist_objects(
        admin_client.get(f"{IMAGE_CHANGELIST}?building__isnull=0")
    ) == {with_building}
    assert changelist_objects(
        admin_client.get(f"{IMAGE_CHANGELIST}?is_archived__exact=1")
    ) == {archived}


@pytest.mark.django_db
def test_building_changelist_marks_unclean_markup(admin_client):
    BuildingFactory(history='<p class="x">Unclean</p>', description="<p>Clean</p>")

    row = admin_client.get(BUILDING_CHANGELIST).content.decode()

    assert re.search(r'field-history_is_clean"><img src="[^"]*icon-no', row)
    assert re.search(r'field-description_is_clean"><img src="[^"]*icon-yes', row)


# --- dashboard --------------------------------------------------------------------


@pytest.mark.django_db
def test_dashboard_counts(admin_client):
    ArchitectFactory(is_published=True)
    ArchitectFactory.create_batch(2, is_published=False)
    building = BuildingFactory(is_published=True)
    BuildingFactory(is_published=False)
    BuildingImageFactory(building=building)  # published, related
    BuildingImageFactory(is_published=False)  # unrelated
    BuildingImageFactory(todo_item=ToDoItemFactory(), is_published=False)  # todo
    BuildingImageFactory(is_archived=True, is_published=False)  # archived

    data = admin_client.get(reverse("admin:index")).context["dashboard_data"]

    assert data == {
        "architects": {"published": 1, "unpublished": 2},
        "buildings": {"published": 1, "unpublished": 1},
        "images": {"published": 1, "unrelated": 1, "todos": 1, "archived": 1},
    }


@pytest.mark.django_db
def test_dashboard_groups_open_todos_by_country_and_city(admin_client):
    germany = CountryFactory(name="Germany")
    leipzig = CityFactory(name="Leipzig", country=germany)
    first = ToDoItemFactory(city=leipzig)
    second = ToDoItemFactory(city=leipzig)
    no_city = ToDoItemFactory(city=None)
    ToDoItemFactory(city=leipzig, is_completed=True)

    context = admin_client.get(reverse("admin:index")).context

    assert context["todos_count"] == 3
    grouped = context["grouped_todo_items"]
    assert grouped["Germany"]["count"] == 2
    assert grouped["Germany"]["cities"]["Leipzig"]["count"] == 2
    assert set(grouped["Germany"]["cities"]["Leipzig"]["items"]) == {first, second}
    assert grouped["Unknown Country"]["cities"]["Unknown City"]["items"] == [no_city]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "hour, greeting",
    [(8, "Good morning"), (13, "Good afternoon"), (20, "Good evening")],
)
def test_dashboard_greeting_depends_on_the_time(admin_client, hour, greeting):
    import datetime

    fake_now = datetime.datetime(2026, 1, 5, hour, 0)
    with patch("modernism.admin.datetime") as mock_datetime:
        mock_datetime.now.return_value = fake_now
        context = admin_client.get(reverse("admin:index")).context

    assert context["custom_index_title"] == f"{greeting} 👋"
    assert context["custom_index_date"] == "5 January 2026"
