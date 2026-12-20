"""Draws apple-touch-icon.png into frontend/public: the favicon as a 180
pixel square, for iMessage, which seemed not to read the SVG, and an iPhone's
home screen.

    uv run --with playwright --with pillow python design/icon/draw.py

The large picture a shared link shows is drawn by the server (backend/preview.py).

Playwright needs a Chromium: `uv run --with playwright playwright install
chromium` once, or point CHROMIUM at one.
"""

import io
import os
import re
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

PUBLIC = Path(__file__).resolve().parents[2] / "frontend" / "public"
SIZE = 180


def main():
    icon = (PUBLIC / "favicon.svg").read_text()
    # iOS rounds the icon's corners itself, and fills what is transparent with black.
    icon = re.sub(r' rx="[\d.]+"', "", icon)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        page = browser.new_page(viewport={"width": SIZE, "height": SIZE})
        page.set_content(f'<body style="margin:0">{icon.replace("<svg ", f"<svg width={SIZE} height={SIZE} ")}</body>')
        Image.open(io.BytesIO(page.screenshot())).save(PUBLIC / "apple-touch-icon.png", optimize=True)
        browser.close()


if __name__ == "__main__":
    main()
