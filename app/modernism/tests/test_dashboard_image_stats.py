import re
from html import unescape

import pytest
from django.urls import reverse
from mia_buildings.models import BuildingImage


@pytest.mark.django_db
def test_unrelated_images_exclude_archived_in_count_and_linked_list(admin_client):
    unrelated = BuildingImage.objects.create(title="unrelated")
    BuildingImage.objects.create(title="archived", is_archived=True)

    response = admin_client.get(reverse("admin:index"))

    assert response.context["dashboard_data"]["images"]["unrelated"] == 1
    html = response.content.decode()
    assert "Uploaded - Archived - ToDos - Unrelated" in html

    link = re.search(r'href="([^"]*todo_item__isnull=1[^"]*)"', html).group(1)
    changelist = admin_client.get(unescape(link))

    assert changelist.status_code == 200
    assert list(changelist.context["cl"].queryset) == [unrelated]
