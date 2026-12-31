from factory import Sequence, SubFactory
from factory.django import DjangoModelFactory
from faker import Faker

from mia_facts.models import (
    Author,
    City,
    Country,
    Fact,
    FactCategory,
    FactImage,
    Photographer,
    Source,
    University,
)

fake = Faker()


class CountryFactory(DjangoModelFactory):
    name = Sequence(lambda n: f"{fake.country()}{n}")

    class Meta:
        model = Country


class CityFactory(DjangoModelFactory):
    name = Sequence(lambda n: f"{fake.city()}{n}")
    country = SubFactory(CountryFactory)

    class Meta:
        model = City


class FactFactory(DjangoModelFactory):
    title = Sequence(lambda n: f"{fake.name()}{n}")

    class Meta:
        model = Fact


class FactCategoryFactory(DjangoModelFactory):
    name = Sequence(lambda n: f"Category {n}")

    class Meta:
        model = FactCategory


class FactImageFactory(DjangoModelFactory):
    title = Sequence(lambda n: f"Fact image {n}")

    class Meta:
        model = FactImage


class UniversityFactory(DjangoModelFactory):
    name = Sequence(lambda n: f"University {n}")

    class Meta:
        model = University


class AuthorFactory(DjangoModelFactory):
    last_name = Sequence(lambda n: f"{fake.last_name()}{n}")

    class Meta:
        model = Author


class PhotographerFactory(DjangoModelFactory):
    first_name = Sequence(lambda n: f"Photo{n}")
    last_name = Sequence(lambda n: f"{fake.last_name()}{n}")

    class Meta:
        model = Photographer


class SourceFactory(DjangoModelFactory):
    title = Sequence(lambda n: f"Source {n}")
    source_type = Source.SourceType.WEBSITE

    class Meta:
        model = Source
