"""Checks that a HEAD request, which asks only whether an address leads
anywhere, is answered as a GET is.

Usage: uv run --with pytest pytest test_head.py

The pages come from the frontend's build (npm run build in frontend), and
their checks are skipped without it.
"""

import pytest

import app
import prerender
import search
from test_compression import needs_build, site  # noqa: F401  (site is a fixture)
from test_responses import client  # noqa: F401  (a fixture)


@pytest.fixture(scope="module")
def pages(site, index):  # noqa: F811
    app.app.state.browse = prerender.browse([search.public(p) for p in index.corpus.projects])
    return site


@pytest.mark.parametrize(
    "path, status",
    [
        ("/sitemap.xml", 200),
        ("/card.png", 200),
        *(
            pytest.param(path, status, marks=needs_build)
            for path, status in [
                ("/", 200),
                ("/p/PROJECT", 200),
                ("/p/0", 404),
                ("/browse", 200),
                ("/browse/2020", 200),
                ("/browse/1900", 404),
                ("/llms.txt", 200),
                ("/.well-known/llms.txt", 200),
            ]
        ),
    ],
)
@pytest.mark.parametrize("accept", ["text/html", "text/markdown"])
def test_head_is_answered_as_get(pages, index, path, status, accept):
    path = path.replace("PROJECT", str(index.corpus.projects[0]["share"]))
    got, asked = (pages.request(method, path, headers={"Accept": accept}) for method in ("GET", "HEAD"))
    assert (got.status_code, asked.status_code) == (status, status)
    assert got.content and not asked.content
    assert asked.headers == got.headers
