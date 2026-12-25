"""Checks of how the server sends the frontend's files (see app).

Usage: uv run --with pytest pytest test_app.py
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import app


@pytest.fixture
def client(tmp_path):
    (tmp_path / "index-abc.js").write_text("run()")
    site = FastAPI()
    site.mount("/assets", app.Assets(directory=tmp_path))
    return TestClient(site)


def test_a_browser_may_keep_an_asset_for_good(client):
    sent = client.get("/assets/index-abc.js")
    assert (sent.status_code, sent.text) == (200, "run()")
    assert "immutable" in sent.headers["cache-control"]
    again = client.get("/assets/index-abc.js", headers={"If-None-Match": sent.headers["etag"]})
    assert again.status_code == 304
    assert "immutable" in again.headers["cache-control"]


def test_an_asset_that_is_not_there_is_not_kept(client):
    # While a deploy is under way, a page the new server sent may ask the old
    # one for a file it lacks.
    missing = client.get("/assets/index-old.js")
    assert missing.status_code == 404
    assert "cache-control" not in missing.headers


def test_an_answer_names_the_app_the_server_has(monkeypatch):
    monkeypatch.setattr(app, "APP", "/assets/index-abc.js")
    site = TestClient(app.app)
    assert site.get("/api/health").headers["x-app"] == "/assets/index-abc.js"
    assert "x-app" not in site.get("/robots.txt").headers
