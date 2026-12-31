from factory import Sequence, SubFactory
from factory.django import DjangoModelFactory, ImageField
from faker import Faker
from mia_facts.tests.factories import CityFactory

from mia_buildings.models import (
    AccessType,
    Building,
    BuildingImage,
    BuildingType,
    ConstructionType,
    Detail,
    Facade,
    Position,
    Roof,
    Window,
)

fake = Faker()


class BuildingFactory(DjangoModelFactory):
    """A building in a city. Pass city=None for a building without a city."""

    name = Sequence(lambda n: f"{fake.catch_phrase()} {n}")
    city = SubFactory(CityFactory)

    class Meta:
        model = Building


class BuildingImageFactory(DjangoModelFactory):
    """A building image with a real (tiny) JPEG file."""

    title = Sequence(lambda n: f"Image {n}")
    image = ImageField(
        filename=Sequence(lambda n: f"image-{n}.jpg"), width=20, height=20
    )

    class Meta:
        model = BuildingImage


class BuildingTypeFactory(DjangoModelFactory):
    name = Sequence(lambda n: f"Building type {n}")

    class Meta:
        model = BuildingType


class AccessTypeFactory(DjangoModelFactory):
    name = Sequence(lambda n: f"Access type {n}")

    class Meta:
        model = AccessType


class PositionFactory(DjangoModelFactory):
    name = Sequence(lambda n: f"Position {n}")

    class Meta:
        model = Position


class DetailFactory(DjangoModelFactory):
    name = Sequence(lambda n: f"Detail {n}")

    class Meta:
        model = Detail


class WindowFactory(DjangoModelFactory):
    name = Sequence(lambda n: f"Window {n}")

    class Meta:
        model = Window


class RoofFactory(DjangoModelFactory):
    name = Sequence(lambda n: f"Roof {n}")

    class Meta:
        model = Roof


class FacadeFactory(DjangoModelFactory):
    name = Sequence(lambda n: f"Facade {n}")

    class Meta:
        model = Facade


class ConstructionTypeFactory(DjangoModelFactory):
    name = Sequence(lambda n: f"Construction type {n}")

    class Meta:
        model = ConstructionType
