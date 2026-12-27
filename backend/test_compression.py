"""Checks of which answers are sent compressed, and that a client gets the
same body either way.

Usage: uv run --with pytest pytest test_compression.py

The pages and files come from the frontend's build (npm run build in
frontend), and their checks are skipped without it.
"""

import json

import anyio
import pytest

import app
import prerender
from test_responses import client  # noqa: F401  (a fixture)

needs_build = pytest.mark.skipif(not app.FRONTEND_DIR.exists(), reason="the frontend's build is missing")
SEARCH = "/api/site/search?q=sleep&n=30"
PNG = b"\x89PNG" + bytes(5000)


@pytest.fixture(scope="module")
def site(client, index):  # noqa: F811
    state, projects = app.app.state, index.corpus.projects
    state.known = set()
    state.names = app.Fixed(json.dumps({"names": index.people.completions}).encode(), "application/json")
    state.sitemap = app.Fixed(prerender.sitemap([p["share"] for p in projects], []), "application/xml")
    state.home, state.preview_tags = prerender.home(projects), prerender.preview_tags(len(projects))
    state.card = PNG
    return client


def get(site, path, encoding="gzip, br", **headers):
    return site.get(path, headers={"Accept-Encoding": encoding, **headers})


def varies(resp) -> set[str]:
    return {x.strip().lower() for x in resp.headers.get("vary", "").split(",")}


@pytest.mark.parametrize("path", [SEARCH, "/api/names", "/sitemap.xml", pytest.param("/", marks=needs_build)])
def test_an_answer_is_compressed_for_who_takes_it(site, path):
    packed, plain = get(site, path), get(site, path, "identity")
    assert packed.headers["content-encoding"] == "gzip" and "content-encoding" not in plain.headers
    assert int(packed.headers["content-length"]) < len(plain.content) / 1.5
    assert packed.content == plain.content
    assert "accept-encoding" in varies(packed) and "accept-encoding" in varies(plain)


@pytest.mark.parametrize("path", [SEARCH, "/api/names", "/sitemap.xml"])
@pytest.mark.parametrize("encoding", ["", "br", "gzip;q=0", "br, GZIP; q=0.0", "gzip;q=none"])
def test_it_is_plain_for_who_does_not(site, path, encoding):
    assert "content-encoding" not in get(site, path, encoding).headers


def test_what_would_gain_nothing_goes_as_it_is(site):
    card = get(site, "/card.png")
    assert card.content == PNG and "content-encoding" not in card.headers
    health = get(site, "/api/health")
    assert health.json()["ok"] and "content-encoding" not in health.headers
    event = site.post("/api/event", content=b"{}")
    assert event.status_code == 204 and "content-encoding" not in event.headers


@needs_build
@pytest.mark.parametrize("accept, media_type", [("text/html", "text/html"), ("text/markdown", "text/markdown")])
def test_a_page_varies_by_both_its_headers(site, accept, media_type):
    page = get(site, "/", Accept=accept)
    assert page.headers["content-encoding"] == "gzip" and page.headers["content-type"].startswith(media_type)
    assert {"accept", "accept-encoding"} <= varies(page)
    assert ("accept-ch" in page.headers) == (media_type == "text/html")


@needs_build
def test_the_frontend_s_files_go_as_they_are(site):
    files = [f for f in app.FRONTEND_DIR.rglob("*") if f.is_file()]
    assert {f.suffix for f in files} >= {".js", ".css", ".woff2", ".txt", ".html"}
    for f in files:
        path = f"/{f.relative_to(app.FRONTEND_DIR)}"
        whole = get(site, path)
        assert whole.content == f.read_bytes() and int(whole.headers["content-length"]) == len(whole.content)
        assert "content-encoding" not in whole.headers
        etag = whole.headers["etag"]
        assert get(site, path, **{"If-None-Match": etag}).status_code == 304
        part = get(site, path, Range="bytes=10-59", **{"If-Range": etag})
        assert part.status_code == 206 and part.content == whole.content[10:60]


@needs_build
@pytest.mark.parametrize("path", ["/llms.txt", "/.well-known/llms.txt"])
def test_a_client_may_hang_up_before_a_file_arrives(site, path):
    messages = iter([{"type": "http.request", "body": b"", "more_body": False}])

    async def receive():
        return next(messages, {"type": "http.disconnect"})

    async def send(message):
        pass

    headers = [(b"host", b"prowl.nu"), (b"accept-encoding", b"gzip")]
    scope = {"type": "http", "method": "GET", "path": path, "raw_path": path.encode(), "root_path": "", "scheme": "https", "http_version": "1.1", "query_string": b"", "headers": headers}
    anyio.run(app.app, scope, receive, send)
