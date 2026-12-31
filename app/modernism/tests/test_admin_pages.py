"""Smoke tests for every model registered in the admin: every page renders, and every change
form can be saved back unchanged (as the browser sends it). This is the main safety net for
Django upgrades, which tend to change admin templates, widgets and form handling."""

import datetime

import pytest
from django import forms
from django.contrib import admin
from django.contrib.admin.widgets import RelatedFieldWidgetWrapper
from django.contrib.auth.models import Group, User
from django.forms.models import model_to_dict
from django.urls import reverse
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
from mia_facts.tests.factories import (
    AuthorFactory,
    CityFactory,
    CountryFactory,
    FactCategoryFactory,
    FactFactory,
    FactImageFactory,
    PhotographerFactory,
    SourceFactory,
    UniversityFactory,
)
from mia_general.tests.factories import ToDoItemFactory
from mia_people.tests.factories import (
    ArchitectFactory,
    DeveloperFactory,
    ProfessorFactory,
)
from rest_framework.authtoken.models import Token

MODELS = sorted(admin.site._registry, key=lambda m: m._meta.label)
MODEL_IDS = [m._meta.label for m in MODELS]


@pytest.fixture
def populated(db, image_file):
    """One object of every admin model, linked like real data, so that list columns and
    inlines have something to show."""
    country = CountryFactory(name="Germany")
    city = CityFactory(name="Leipzig", country=country)
    todo = ToDoItemFactory(city=city)
    building = BuildingFactory(
        is_published=True,
        city=city,
        access_type=AccessTypeFactory(),
        description="<p>Text</p>",
    )
    for relation, factory in [
        ("building_types", BuildingTypeFactory),
        ("positions", PositionFactory),
        ("details", DetailFactory),
        ("windows", WindowFactory),
        ("roofs", RoofFactory),
        ("facades", FacadeFactory),
        ("construction_types", ConstructionTypeFactory),
    ]:
        getattr(building, relation).add(factory())
    architect = ArchitectFactory(
        is_published=True, birth_place=city, description="<p>Bio</p>"
    )
    building.architects.add(architect)
    building.developers.add(DeveloperFactory(is_published=True, death_place=city))
    ProfessorFactory(is_published=True).architect_mentors.add(architect)
    source = SourceFactory()
    source.authors.add(AuthorFactory())
    building.sources.add(source)
    image = BuildingImageFactory(
        building=building,
        photographer=PhotographerFactory(),
        is_feed_image=True,
        todo_item=todo,
    )
    image.tags.add(
        "Leipzig", "Germany"
    )  # what BuildingImageAdmin.save_model adds anyway
    fact = FactFactory(is_published=True, title="Leipzig")
    fact.categories.add(FactCategoryFactory())
    FactImageFactory(fact=fact, image=image_file("fact.jpg"))
    UniversityFactory(city=city)
    Group.objects.create(name="Editors")
    Token.objects.create(user=User.objects.create_user("api-user"))


def admin_url(model, view, *args):
    return reverse(
        f"admin:{model._meta.app_label}_{model._meta.model_name}_{view}", args=args
    )


@pytest.mark.django_db
@pytest.mark.parametrize("model", MODELS, ids=MODEL_IDS)
def test_admin_pages_render(admin_client, populated, model):
    obj = model.objects.first()
    model_admin = admin.site._registry[model]
    urls = [
        admin_url(model, "changelist"),
        admin_url(model, "add"),
        admin_url(model, "change", obj.pk),
        admin_url(model, "delete", obj.pk),
        admin_url(model, "history", obj.pk),
    ]
    if model_admin.search_fields:
        urls.append(admin_url(model, "changelist") + "?q=Leipzig")

    for url in urls:
        response = admin_client.get(url)
        assert response.status_code == 200, url


@pytest.mark.django_db
@pytest.mark.parametrize("model", MODELS, ids=MODEL_IDS)
def test_change_form_saves_unchanged(admin_client, populated, model):
    obj = model.objects.first()
    before = snapshot(obj)
    url = admin_url(model, "change", obj.pk)
    page = admin_client.get(url)

    response = admin_client.post(url, {**post_data_of(page), "_save": "Save"})

    errors = (
        response.context and response.context.get("errors"),
        response.context and response.context.get("inline_admin_formsets"),
    )
    assert response.status_code == 302, errors
    assert response.url == admin_url(model, "changelist")
    pk_name = (
        model._meta.pk.attname
    )  # TokenProxy.pk is the user id, not the primary key
    saved = model.objects.get(**{pk_name: getattr(obj, pk_name)})
    assert snapshot(saved) == before


def snapshot(obj) -> dict:
    """All editable values of obj, including many-to-many relations and inline objects."""
    values = {k: _comparable(v) for k, v in model_to_dict(obj).items()}
    for relation in obj._meta.related_objects:
        if relation.one_to_many and relation.related_model._meta.label in INLINE_MODELS:
            related = getattr(obj, relation.get_accessor_name()).order_by("pk")
            values[relation.name] = [snapshot(r) for r in related]
    return values


def _comparable(value):
    if hasattr(value, "url"):  # file
        return str(value)
    if isinstance(
        value, datetime.datetime
    ):  # the admin's date/time widget has no microseconds
        return value.replace(microsecond=0)
    return value


INLINE_MODELS = {
    "mia_buildings.BuildingImage",
    "mia_facts.FactImage",
    "taggit.TaggedItem",
}


@pytest.mark.django_db
def test_admin_requires_staff_login(client, populated):
    response = client.get(reverse("admin:index"))

    assert response.status_code == 302
    assert response.url.startswith("/admin/login/")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "app_label", ["mia_buildings", "mia_people", "mia_facts", "mia_general"]
)
def test_app_index_pages_render(admin_client, app_label):
    response = admin_client.get(reverse("admin:app_list", args=[app_label]))

    assert response.status_code == 200
    assert "admin/app_index.html" in [t.name for t in response.templates]


# --- helpers ----------------------------------------------------------------------


def post_data_of(response) -> dict:
    """The POST data a browser would send for the admin change form in `response`."""
    data = {}
    forms_to_send = [response.context["adminform"].form]
    for inline in response.context["inline_admin_formsets"]:
        formset = inline.formset
        forms_to_send += [formset.management_form, *formset.forms]
    for form in forms_to_send:
        for name, field in form.fields.items():
            data.update(_field_data(form[name], field))
    return data


def _field_data(bound_field, field) -> dict:
    key = bound_field.html_name
    widget = field.widget
    if isinstance(widget, RelatedFieldWidgetWrapper):
        widget = widget.widget
    value = bound_field.value()

    if field.disabled or isinstance(field, forms.FileField):
        return {}  # not sent / keep the existing file
    if isinstance(widget, forms.CheckboxInput):
        return {key: "on"} if value else {}
    if isinstance(widget, forms.MultiWidget):
        parts = value if isinstance(value, list | tuple) else widget.decompress(value)
        return {
            f"{key}_{i}": sub_widget.format_value(part) or ""
            for i, (sub_widget, part) in enumerate(
                zip(widget.widgets, parts, strict=True)
            )
        }
    if isinstance(widget, forms.widgets.ChoiceWidget):
        values = widget.format_value(value)
        if widget.allow_multiple_selected:
            return {key: values}
        return {key: values[0] if values else ""}
    formatted = widget.format_value(value)
    return {key: "" if formatted is None else formatted}
