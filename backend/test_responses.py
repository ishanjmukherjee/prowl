"""Checks that what the API returns is what responses describes, which the
frontend's types are generated from, and that the files written from it are
current.

Usage: uv run --with pytest pytest test_responses.py
"""

import json
import re

import pytest
from fastapi.testclient import TestClient

import app
import brief
import querylog
import responses
import search
from test_prerender import draw, parts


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
    resp = client.get("/api/site/search", params=params)
    assert resp.status_code == 200
    responses.SearchResponse.model_validate(resp.json())


def test_a_search_sent_ahead_of_its_visitor_is_answered_and_not_logged(client, monkeypatch):
    logged = []
    monkeypatch.setattr(app.app.state.log, "put", lambda visit, kind, *_: logged.append((visit, kind)))
    sent = [client.get("/api/site/search", params={"q": "sleep"}, headers={"X-Visit": f"visit-{cause}", "X-Cause": cause}).json() for cause in ("ahead", "page")]
    assert sent[0] == sent[1] and sent[0]["results"]
    assert logged == [("visit-page", "search")]


def test_the_searches_show_what_they_check(client):
    # Else the parameters above leave a part of SearchResponse unchecked.
    assert client.get("/api/site/search", params={"q": "mahler", "discipline": ["music", "history"]}).json()["filed"]
    assert client.get("/api/site/search", params={"q": "neuroscence"}).json()["read"]
    assert any(p["named"] for p in client.get("/api/site/search", params={"q": "Isabella Spinelli"}).json()["results"])


@pytest.mark.parametrize("params", [{}, {"q": "sleep and memory", "n": 50}, {"q": "Isabella Spinelli", "source": ["expo", "nurj"], "from": 2015, "sort": "recent"}])
def test_an_agents_search_answers_as_an_agent_response(client, params):
    resp = client.get("/api/search", params=params)
    assert resp.status_code == 200
    answer = responses.AgentResponse.model_validate(resp.json())
    assert 0 < len(answer.results) <= params.get("n", 10)
    assert resp.text.startswith('{"total":')


# Each of SearchParams' parameters, with a value that changes what this finds.
ASKED = {"q": "music", "n": 20}
CHANGES = {
    "q": "sleep",
    "source": "theses",
    "from": 2015,
    "to": 2010,
    "discipline": ["humanities", "biology"],
    "sort": "recent",
    "n": 5,
    "offset": 3,
}


def both(client, params) -> tuple[dict, dict]:
    agents, site = (client.get(path, params=params) for path in ("/api/search", "/api/site/search"))
    assert agents.status_code == site.status_code == 200
    return agents.json(), site.json()


def test_every_parameter_changes_what_both_searches_find(client):
    assert CHANGES.keys() == {f.alias or name for name, f in app.SearchParams.model_fields.items()}
    before = both(client, ASKED)
    for name, value in CHANGES.items():
        agents, site = both(client, ASKED | {name: value})
        assert agents["total"] == site["total"] > 0
        assert [p["url"] for p in agents["results"]] == [f"https://prowl.nu/p/{p['share']}" for p in site["results"]]
        assert agents["results"] != before[0]["results"] and site["results"] != before[1]["results"], name


def test_an_areas_id_stands_for_its_disciplines(client):
    def filed(*chosen):
        return client.get("/api/site/search", params={"q": "music", "discipline": chosen}).json()["filed"]

    assert filed("humanities") is None and filed("humanities", "history") is None
    assert filed("humanities", "music")["of"] == 2


@pytest.mark.parametrize("path, unknown", [("/api/search", "all"), ("/api/search", "verbatim"), ("/api/site/search", "subject")])
def test_a_parameter_a_search_does_not_take_is_refused(client, path, unknown):
    resp = client.get(path, params={"q": "music", unknown: "1"})
    assert resp.status_code == 422 and resp.json()["detail"][0]["loc"] == ["query", unknown]


def test_a_result_is_filed_under_the_sources_that_find_it(client):
    for source in search.FILTERS:
        results = client.get("/api/search", params={"source": source, "n": 50}).json()["results"]
        assert results and all(source in p["sources"] for p in results)


def test_every_project_is_a_brief(index):
    for p in index.corpus.projects:
        b = responses.Brief.model_validate(brief.brief(p))
        assert b.students or b.advisors
        assert len(b.excerpt or "") <= brief.EXCERPT_CHARS + 1


def test_a_project_answers_as_a_project_response(client, index):
    share = index.corpus.projects[0]["share"]
    resp = client.get(f"/api/project/{share}")
    assert resp.status_code == 200
    responses.ProjectResponse.model_validate(resp.json())


@pytest.mark.skipif(not app.FRONTEND_DIR.exists(), reason="the frontend is not built")
def test_a_drawn_page_adds_what_the_api_answers_and_no_more(client, index, tmp_path, monkeypatch):
    share = index.corpus.projects[0]["share"]
    answer = client.get(f"/api/project/{share}").json()
    monkeypatch.setattr(app.app.state, "preview_tags", "", raising=False)
    monkeypatch.setattr(app, "drawn", None)
    plain = client.get(f"/p/{share}").text
    monkeypatch.setattr(app, "drawn", draw(tmp_path / "drawn.db", [answer["project"], *answer["similar"]]))
    page = client.get(f"/p/{share}").text
    script = re.search(r"<script>window\.drawn=.*?</script>", page)[0]
    assert parts(script)[0] == answer
    assert page.replace(script, "").replace(app.font_tag, "") == plain


def test_the_schema_is_current():
    assert responses.SCHEMA.read_text() == responses.schema_text(), "run uv run python -m responses"


def test_the_fixtures_are_current(index):
    fixtures = json.loads(responses.FIXTURES.read_text())
    current = {id: search.public(index.corpus.projects[index.corpus.position[id]]) for id in fixtures}
    assert responses.FIXTURES.read_text() == responses.fixtures_text(current), "run uv run python -m responses"


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"q": "sleep"},
        {"q": "sleep", "all": "1", "source": "expo", "discipline": ["neuroscience", "psychology"]},
        {"q": "Isabella Spinelli", "from": 2015},
        {"q": '"climate change"', "source": ["surg", "nurj"], "to": 2018},
        {"source": ["surg", "ay_urg"], "from": 2012, "to": 2016, "discipline": "humanities"},
    ],
)
def test_a_count_is_what_choosing_it_alone_finds(client, params):
    def find(change: dict) -> dict:
        return client.get("/api/site/search", params={"n": 1} | params | change).json()

    def matches(change: dict) -> int:
        found = find(change)
        return found["total"] - (found["weaker"] if "all" in params else 0)

    counts = find({})["counts"]
    assert list(counts["sources"]) == list(search.FILTERS) and any(counts["sources"].values())
    assert counts["sources"] == {f: matches({"source": f}) for f in search.FILTERS}
    assert counts["disciplines"] == {d: matches({"discipline": d}) for d in app.IDS}
