"""The large picture a shared link shows (og:image), served as /card.png:
the wordmark over one line saying what the site holds, 1200 by 630.

The line says how many projects the index holds, rounded down to a hundred
as the home page's header does, so the server draws the card when it starts
(draw), and every page names it by an address that carries that number
(prerender.preview_tags), so that a site that kept the last card fetches the
new one.

It is drawn with Pillow, which lays out text with kerning only through Raqm,
and Raqm loads only where FriBidi is installed (libfribidi0 in the
Dockerfile); without it the line is drawn unkerned, so draw refuses. It
matches, to within a pixel, what Chromium drew from the same rules, which
made the card before the server did.

Three things are set by eye, after a designer's review of the first card:

- The wordmark is drawn in a warm black. The site's text colour is faintly
  violet, which against the cream and the warm grey of the line under it made
  the word look pasted on.
- It is centred by its ink, not its box. An italic leans, so centring the box
  set its weight about 14 pixels left of the line's, and the P's foot hung well
  past the line's start. The word's centre of ink is put on the line's.
- Its letters are spaced in design/wordmark/draw.py, as everywhere else.

To see a card without starting the server:

    uv run python preview.py PROJECTS [OUT]
"""

import io
import json
import re
import sys
from pathlib import Path

import numpy as np
from fontTools.ttLib import TTFont
from PIL import Image, ImageChops, ImageDraw, ImageFont, features

ROOT = Path(__file__).resolve().parents[1]
WORDMARK_PATH = ROOT / "frontend" / "src" / "wordmark.json"
# The site's font, which the Dockerfile copies from the frontend's install.
FONT = ROOT / "frontend/node_modules/@fontsource-variable/instrument-sans/files/instrument-sans-latin-wght-normal.woff2"

FIRST_YEAR = 1980  # as the header's FIRST_YEAR in frontend/src/App.tsx
WIDTH, HEIGHT = 1200, 630
BACKGROUND = "#fdfaf4"  # the site's --bg
INK = "#211c18"
GREY = "#74665b"  # the site's --muted
WORDMARK = 230  # the wordmark's height
TEXT = 44  # the line's size
LEADING = 1.3
GAP = 56  # between the wordmark and the line
MEASURE = 900  # the line's longest; it breaks after "undergraduate"
SAMPLES = 8  # the wordmark is filled at this many times its size, then shrunk, to smooth its edges


def shown(projects: int) -> int:
    """The number the card gives: the count rounded down to a hundred."""
    return projects // 100 * 100


def line(projects: int) -> str:
    return f"Search {shown(projects):,} Northwestern undergraduate research projects since {FIRST_YEAR}"


def contours(d: str) -> list[list[tuple[float, float]]]:
    """The outlines of an SVG path of M, L, C and Z, its curves cut into
    short straight lines."""
    out, points, pen = [], [], (0.0, 0.0)
    tokens = re.findall(r"[A-Za-z]|-?[\d.]+(?:e-?\d+)?", d)
    i = 0

    def numbers(n: int) -> list[float]:
        nonlocal i
        i += n
        return [float(t) for t in tokens[i - n : i]]

    while i < len(tokens):
        command = tokens[i]
        i += 1
        if command == "M":
            if points:
                out.append(points)
            pen = tuple(numbers(2))
            points = [pen]
        elif command == "L":
            pen = tuple(numbers(2))
            points.append(pen)
        elif command == "C":
            x1, y1, x2, y2, x3, y3 = numbers(6)
            x0, y0 = pen
            for k in range(1, 25):
                t = k / 24
                u = 1 - t
                points.append((
                    u**3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t**3 * x3,
                    u**3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y3,
                ))
            pen = (x3, y3)
        elif command == "Z":
            if points:
                out.append(points)
            points = []
        else:
            raise ValueError(f"the wordmark's path has a {command}, which contours does not read")
    if points:
        out.append(points)
    return out


def wordmark() -> Image.Image:
    """The wordmark's coverage, WORDMARK pixels tall, filled even-odd as the
    site's SVG fills it."""
    mark = json.loads(WORDMARK_PATH.read_text())
    scale = WORDMARK / mark["height"] * SAMPLES
    size = (round(mark["width"] * WORDMARK / mark["height"]), WORDMARK)
    fill = Image.new("1", (size[0] * SAMPLES, size[1] * SAMPLES))
    for outline in contours(mark["path"]):
        one = Image.new("1", fill.size)
        ImageDraw.Draw(one).polygon([(x * scale, y * scale) for x, y in outline], fill=1)
        fill = ImageChops.logical_xor(fill, one)
    return fill.convert("L").resize(size, Image.Resampling.BOX)


def ink_centre(coverage: Image.Image) -> float:
    """The x of the centre of ink: each pixel weighed by its coverage, faint
    edges of the line's letters left out."""
    ink = np.asarray(coverage, dtype=float)
    ink[ink < 10] = 0
    return (ink.sum(axis=0) * np.arange(ink.shape[1])).sum() / ink.sum()


def draw(projects: int) -> bytes:
    """The card as a PNG, for an index of this many projects."""
    if not features.check("raqm"):
        raise RuntimeError("Pillow cannot load Raqm, so the card's line would be drawn unkerned: install FriBidi (libfribidi0)")
    font = TTFont(FONT)
    font.flavor = None
    ttf = io.BytesIO()
    font.save(ttf)
    ttf.seek(0)
    ascent, descent, em = font["hhea"].ascent, -font["hhea"].descent, font["head"].unitsPerEm
    face = ImageFont.truetype(ttf, TEXT, layout_engine=ImageFont.Layout.RAQM)

    # Broken as a browser breaks it, at the last space that fits.
    lines = [""]
    for word in line(projects).split():
        longer = f"{lines[-1]} {word}".strip()
        if face.getlength(longer) <= MEASURE or not lines[-1]:
            lines[-1] = longer
        else:
            lines.append(word)

    # Laid out as a page would lay out the wordmark over a paragraph, the two
    # centred together top to bottom, each line's baseline where CSS puts it.
    mark = wordmark()
    height = TEXT * LEADING
    top = (HEIGHT - (WORDMARK + GAP + height * len(lines))) / 2
    text = Image.new("L", (WIDTH, HEIGHT))
    pen = ImageDraw.Draw(text)
    for n, words in enumerate(lines):
        baseline = top + WORDMARK + GAP + n * height + (height - (ascent + descent) * TEXT / em) / 2 + ascent * TEXT / em
        pen.text((WIDTH / 2, baseline), words, font=face, fill=255, anchor="ms")
    left = (WIDTH - mark.width) / 2
    left += round(ink_centre(text) - left - ink_centre(mark))

    card = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    card.paste(GREY, (0, 0, WIDTH, HEIGHT), mask=text)
    card.paste(INK, (round(left), round(top), round(left) + mark.width, round(top) + mark.height), mask=mark)
    out = io.BytesIO()
    card.save(out, "PNG", optimize=True)
    return out.getvalue()


if __name__ == "__main__":
    count = int(sys.argv[1])
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "card.png")
    out.write_bytes(draw(count))
    print(f'{out}: "{line(count)}"')
