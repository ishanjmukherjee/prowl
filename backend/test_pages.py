"""Checks the pages the server makes from the built frontend, where it is
built.

Usage: uv run --with pytest pytest test_pages.py
"""

import re

import pytest

import app


@pytest.mark.skipif(not app.FRONTEND_DIR.exists(), reason="the frontend is not built")
def test_a_browse_page_runs_no_script():
    # Else there is nothing to leave out.
    assert "window.early" in app.page
    assert re.findall(r"<script([^>]*)>", app.shell) == [' type="application/ld+json"']
