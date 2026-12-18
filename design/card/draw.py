"""Draws the images that link previews show, into frontend/public.

    uv run --with playwright --with numpy --with pillow python design/card/draw.py [PROJECTS]

card.png is the large picture a shared link shows (og:image): the wordmark
over one line saying what the site holds, 1200 by 630. apple-touch-icon.png
is the favicon as a 180 pixel square, for iMessage, which seemed not to
read the SVG, and an iPhone's home screen.

The card says how many projects the index holds, rounded down to a hundred as
the home page's header does, so it needs drawing again only when that number
passes the next hundred. PROJECTS defaults to the count prowl.nu gives in its
head.

Three things are set by eye, after a designer's review of the first card:

- The wordmark is drawn in a warm black. The site's text colour is faintly
  violet, which against the cream and the warm grey of the line under it made
  the word look pasted on.
- It is centred by its ink, not its box. An italic leans, so centring the box
  set its weight about 14 pixels left of the line's, and the P's foot hung well
  past the line's start. The word's centre of ink is put on the line's.
- Its letters are spaced in design/wordmark/draw.py, as everywhere else.

Playwright needs a Chromium: `uv run --with playwright playwright install
chromium` once, or point CHROMIUM at one.
"""

import base64
import io
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
FONT = FRONTEND / "node_modules/@fontsource-variable/instrument-sans/files/instrument-sans-latin-wght-normal.woff2"

FIRST_YEAR = 1980  # as the header's FIRST_YEAR in frontend/src/App.tsx
WIDTH, HEIGHT = 1200, 630
BACKGROUND = "#fdfaf4"  # the site's --bg
INK = "#211c18"
GREY = "#74665b"  # the site's --muted
WORDMARK = 230  # the wordmark's height
TEXT = 44  # the line's size
GAP = 56  # between the wordmark and the line
MEASURE = 900  # the line's longest; it breaks after "undergraduate"


def projects() -> int:
    if len(sys.argv) > 1:
        return int(sys.argv[1])
    request = urllib.request.Request("https://prowl.nu/", headers={"User-Agent": "Mozilla/5.0 (Prowl card)"})
    page = urllib.request.urlopen(request, timeout=30).read().decode()
    return int(re.search(r'<meta name="projects" content="(\d+)"', page).group(1))


def card(line: str, shift: float = 0, hide: str = "") -> str:
    mark = json.loads((FRONTEND / "src" / "wordmark.json").read_text())
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family: Instrument; src: url(data:font/woff2;base64,{base64.b64encode(FONT.read_bytes()).decode()}) format("woff2"); font-weight: 100 900; }}
body {{ margin: 0; width: {WIDTH}px; height: {HEIGHT}px; background: {BACKGROUND};
  display: flex; flex-direction: column; align-items: center; justify-content: center; }}
svg {{ display: block; height: {WORDMARK}px; transform: translateX({shift}px); }}
p {{ margin: {GAP}px 0 0; max-width: {MEASURE}px; text-align: center;
  font: {TEXT}px/1.3 Instrument; color: {GREY}; }}
{hide} {{ visibility: hidden; }}
</style></head><body>
<svg viewBox="0 0 {mark["width"]} {mark["height"]}"><path d="{mark["path"]}" fill-rule="evenodd" fill="{INK}"/></svg>
<p>{line}</p>
</body></html>"""


def ink_centre(png: bytes) -> float:
    """The x of the centre of ink: each pixel weighed by how much darker
    than the background it is, faint edges of the line's letters left out."""
    pixels = np.asarray(Image.open(io.BytesIO(png)).convert("L"), dtype=float)
    ink = pixels[5, 5] - pixels
    ink[ink < 10] = 0
    return (ink.sum(axis=0) * np.arange(pixels.shape[1])).sum() / ink.sum()


def main():
    count = projects()
    line = f"Search {count // 100 * 100:,} Northwestern undergraduate research projects since {FIRST_YEAR}"
    icon = (FRONTEND / "public" / "favicon.svg").read_text()
    # iOS rounds the icon's corners itself, and fills what is transparent with black.
    icon = re.sub(r' rx="[\d.]+"', "", icon)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})

        def shot(html: str) -> bytes:
            page.set_content(html)
            page.evaluate("document.fonts.ready")
            return page.screenshot()

        shift = round(ink_centre(shot(card(line, hide="svg"))) - ink_centre(shot(card(line, hide="p"))))
        Image.open(io.BytesIO(shot(card(line, shift)))).save(FRONTEND / "public" / "card.png", optimize=True)

        page.set_viewport_size({"width": 180, "height": 180})
        page.set_content(f'<body style="margin:0">{icon.replace("<svg ", "<svg width=180 height=180 ")}</body>')
        Image.open(io.BytesIO(page.screenshot())).save(FRONTEND / "public" / "apple-touch-icon.png", optimize=True)
        browser.close()
    print(f'card.png: "{line}", the wordmark moved {shift:+d}px to centre its ink')


if __name__ == "__main__":
    main()
