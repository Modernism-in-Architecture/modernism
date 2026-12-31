import logging

from django.core.management.base import BaseCommand
from mia_buildings.models import Building

logger = logging.getLogger(__name__)

ALLOWED_LENGTH = 58


def build_seo_title(building: Building) -> str:
    """'<name> in <city> by <architect>', the name shortened to fit ALLOWED_LENGTH.

    With two or more architects only the first is named, followed by 'et al.'.
    """
    architects = building.architects.all()
    number_of_architects = architects.count()
    architect_name = ""
    if number_of_architects:
        architect_name = str(architects.first())
        if number_of_architects > 1:
            architect_name += " et al."

    seo_title_end = f" in {building.city.name}" if building.city else ""
    if architect_name:
        seo_title_end += f" by {architect_name}"

    building_name = building.name
    if len(seo_title_end) + len(building_name) > ALLOWED_LENGTH:
        building_name = f"{building_name[: ALLOWED_LENGTH - len(seo_title_end)]}..."
        logger.info(f"Truncated building with pk {building.pk}:\n{building.name}")

    return f"{building_name}{seo_title_end}"


class Command(BaseCommand):
    help = (
        "Fill the empty SEO titles of published buildings from name, city and "
        "architects. Existing SEO titles are never changed."
    )

    def handle(self, *args, **options):
        buildings = Building.objects.filter(
            is_published=True, seo_title=""
        ).select_related("city")
        filled = 0

        for building in buildings:
            building.seo_title = build_seo_title(building)
            building.save()
            filled += 1
            self.stdout.write(f"{building.pk}: {building.seo_title}")

        self.stdout.write(f"Filled {filled} empty SEO title(s).")
