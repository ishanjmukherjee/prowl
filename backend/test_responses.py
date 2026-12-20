"""Checks that what the API returns is what responses describes, which the
frontend's types are generated from, and that the files written from it are
current.

Usage: uv run --with pytest pytest test_responses.py
"""

import json

import pytest
from fastapi.testclient import TestClient

import app
import corpus
import querylog
import responses
import search
from test_search import StandIn


@pytest.fixture(scope="module")
def index() -> search.Index:
    c = corpus.load()
    return search.Index(c, StandIn(c))


@pytest.fixture(scope="module")
def client(index):
    # Without the lifespan, which loads the real index and draws the preview.
    app.app.state.index = index
    app.app.state.log = querylog.QueryLog()
    return TestClient(app.app, base_url="https://prowl.nu")


def test_every_project_is_a_project(index):
    for p in index.corpus.projects:
        responses.Project.model_validate(search.public(p))


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"q": "sleep and memory", "n": 50},
        {"q": "sleep and memory", "all": "1", "sort": "recent", "offset": 20},
        {"q": "mahler", "discipline": ["music", "history"]},
        {"q": "neuroscence"},
        {"q": "neuroscence", "verbatim": "true"},
        {"q": "Isabella Spinelli", "source": ["expo", "nurj"], "from": 2015, "to": 2026},
    ],
)
def test_a_search_answers_as_a_search_response(client, params):
    resp = client.get("/api/search", params=params)
    assert resp.status_code == 200
    responses.SearchResponse.model_validate(resp.json())


def test_the_searches_show_what_they_check(client):
    # Else the parameters above leave a part of SearchResponse unchecked.
    assert client.get("/api/search", params={"q": "mahler", "discipline": ["music", "history"]}).json()["filed"]
    assert client.get("/api/search", params={"q": "neuroscence"}).json()["read"]
    assert any(p["named"] for p in client.get("/api/search", params={"q": "Isabella Spinelli"}).json()["results"])


def test_a_project_answers_as_a_project_response(client, index):
    share = index.corpus.projects[0]["share"]
    resp = client.get(f"/api/project/{share}")
    assert resp.status_code == 200
    responses.ProjectResponse.model_validate(resp.json())


def test_the_schema_is_current():
    assert responses.SCHEMA.read_text() == responses.schema_text(), "run uv run python -m responses"


def test_the_fixtures_are_current(index):
    fixtures = json.loads(responses.FIXTURES.read_text())
    current = {id: search.public(index.corpus.projects[index.corpus.position[id]]) for id in fixtures}
    assert responses.FIXTURES.read_text() == responses.fixtures_text(current), "run uv run python -m responses"
