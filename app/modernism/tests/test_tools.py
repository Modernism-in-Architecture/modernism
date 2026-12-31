"""Tests for modernism.tools: thumbnail paths and date parsing (used by the API)."""

import datetime
from unittest.mock import patch

import pytest
from django.utils import timezone

from modernism.tools import (
    create_thumbnail_image_path,
    generate_thumbnails_for_image,
    normalize_to_utc,
    parse_date_with_timezone,
)


@pytest.mark.parametrize(
    "alias, expected",
    [
        ("preview", "Biel_Volkshaus.JPG.150x150_q85_crop.jpg"),
        ("feed", "Biel_Volkshaus.JPG.350x350_q85_crop.jpg"),
        ("large", "Biel_Volkshaus.JPG.1300x700_q85.jpg"),
        ("square", "Biel_Volkshaus.JPG.500x500_q85_crop.jpg"),
        ("mobile", "Biel_Volkshaus.JPG.1200x0_q60.jpg"),
    ],
)
def test_thumbnail_path_points_to_the_thumbs_folder(settings, alias, expected):
    settings.MEDIA_URL = "https://modernism.s3.amazonaws.com/"

    path = create_thumbnail_image_path(
        "original_images/Biel_Volkshaus.JPG", settings.THUMBNAIL_PATHS[alias]
    )

    assert (
        path == f"https://modernism.s3.amazonaws.com/original_images/thumbs/{expected}"
    )


def test_parse_date_keeps_an_explicit_timezone():
    parsed = parse_date_with_timezone("2024-12-25T22:34:26.365+01:00")

    assert parsed == datetime.datetime(
        2024, 12, 25, 21, 34, 26, 365000, tzinfo=datetime.UTC
    )
    assert parsed.utcoffset() == datetime.timedelta(hours=1)


def test_parse_date_without_timezone_uses_the_default_timezone(settings):
    settings.TIME_ZONE = "UTC"

    parsed = parse_date_with_timezone("2024-12-25 10:00")

    assert parsed == datetime.datetime(2024, 12, 25, 10, 0, tzinfo=datetime.UTC)
    assert timezone.is_aware(parsed)


def test_parse_date_returns_none_for_garbage():
    assert parse_date_with_timezone("yesterday-ish") is None


def test_normalize_to_utc():
    berlin = datetime.timezone(datetime.timedelta(hours=1))

    utc = normalize_to_utc(datetime.datetime(2024, 1, 1, 12, 0, tzinfo=berlin))

    assert utc == datetime.datetime(2024, 1, 1, 11, 0, tzinfo=datetime.UTC)
    assert utc.tzinfo == datetime.UTC


@pytest.mark.parametrize(
    "is_feed_image, aliases",
    [
        (False, ["mobile", "large"]),
        (True, ["mobile", "large", "feed", "preview", "square"]),
    ],
)
def test_generate_thumbnails_creates_the_aliases(is_feed_image, aliases):
    with patch("modernism.tools.get_thumbnailer") as get_thumbnailer:
        generate_thumbnails_for_image("image.jpg", is_feed_image)

    thumbnailer = get_thumbnailer.return_value
    assert [c.args[0] for c in thumbnailer.__getitem__.call_args_list] == aliases


def test_generate_thumbnails_swallows_errors():
    with patch("modernism.tools.get_thumbnailer", side_effect=OSError("S3 down")):
        generate_thumbnails_for_image("image.jpg", True)  # does not raise
