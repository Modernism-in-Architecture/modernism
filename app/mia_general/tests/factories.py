from factory import Sequence
from factory.django import DjangoModelFactory

from mia_general.models import ToDoItem


class ToDoItemFactory(DjangoModelFactory):
    title = Sequence(lambda n: f"To do {n}")

    class Meta:
        model = ToDoItem
