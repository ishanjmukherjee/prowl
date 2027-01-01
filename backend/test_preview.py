"""Checks of the picture a shared link shows (see preview).

Usage: uv run --with pytest pytest test_preview.py

Drawing it needs the site's font, from the frontend's install (npm ci in
frontend), and is skipped without it.
"""

import io

import pytest
from PIL import Image

import prerender
import preview

needs_font = pytest.mark.skipif(not preview.FONT.exists(), reason="the frontend's install, with the site's font, is missing")


def test_the_count_is_rounded_down_to_a_hundred():
    assert preview.line(7821) == "Search 7,800 Northwestern undergraduate research projects since 1980"


def test_the_home_description_gives_the_cards_count():
    head = prerender.home([{"records": [{"year": 1980}, {"year": 2026}]}] * 7821)
    assert head.count("Search 7,800 Northwestern undergraduate research projects from 1980 to 2026") == 2
    assert "7,821" not in head


def test_the_address_changes_with_the_count_it_shows():
    assert f"{prerender.ORIGIN}/card.png?projects=7800" in prerender.preview_tags(7821)
    assert prerender.preview_tags(7821) == prerender.preview_tags(7899)
    assert prerender.preview_tags(7821) != prerender.preview_tags(7900)


@needs_font
def test_the_card_is_the_size_its_tags_give():
    card = Image.open(io.BytesIO(preview.draw(7821)))
    assert card.format == "PNG"
    assert card.size == (preview.WIDTH, preview.HEIGHT)
    tags = prerender.preview_tags(7821)
    assert f'og:image:width" content="{card.width}"' in tags and f'og:image:height" content="{card.height}"' in tags


@needs_font
def test_the_wordmark_is_centred_by_its_ink_on_the_lines():
    card = Image.open(io.BytesIO(preview.draw(7821))).convert("L")
    ink = Image.eval(card, lambda v: 255 - v)
    # The wordmark ends above the 380th row and the line starts below it.
    word, words = ink.crop((0, 0, card.width, 380)), ink.crop((0, 380, card.width, card.height))
    assert abs(preview.ink_centre(word) - preview.ink_centre(words)) < 1.5
