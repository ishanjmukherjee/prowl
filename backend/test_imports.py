"""Checks that the server loads none of the pipeline's scrapers or the packages
only they use (the dependency group "pipeline" in pyproject.toml), which its
image leaves out.

Usage: uv run --with pytest pytest test_imports.py
"""

import subprocess
import sys

PIPELINE_ONLY = ("bs4", "boto3", "pymupdf", "yt_dlp", "pipeline.scrape_surg", "pipeline.parse_expo")


def test_the_server_loads_no_scraper():
    # In a fresh interpreter: other tests import the scrapers into this one.
    loaded = subprocess.run(
        [sys.executable, "-c", f"import sys, app; print(*(m for m in {PIPELINE_ONLY!r} if m in sys.modules))"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert loaded == []
