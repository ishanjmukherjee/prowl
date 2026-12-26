"""Checks the project page drawn by the app, as the server puts it together.

Usage: uv run --with pytest pytest test_prerender.py
"""

import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import corpus
import prerender
import search

# A title that would end the script, were it not escaped.
PROJECTS = [{"share": n, "title": f"</script><!--<script> {n} “é\u2028"} for n in range(1, 41)]


def draw(path: Path, projects: list[dict]) -> prerender.Drawn:
    """What npm run draw writes, but for the cards, which hold only the
    projects' numbers, and the search page's script, which does nothing."""
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE frame (html)")
        db.execute("CREATE TABLE cards (share INTEGER PRIMARY KEY, open, closed)")
        db.execute("CREATE TABLE search (projects, script)")
        db.execute("INSERT INTO search VALUES (?, ?)", (len(projects), "<script>1</script>"))
        db.executemany("INSERT INTO frame VALUES (?)", [("<main>",), ("<h2>",), ("</main>",)])
        db.executemany("INSERT INTO cards VALUES (?, ?, ?)", [(p["share"], f"<b>{p['share']}</b>", f"<i>{p['share']}</i>") for p in projects])
    return prerender.Drawn(path)


@pytest.fixture
def drawn(tmp_path):
    return draw(tmp_path / "drawn.db", PROJECTS)


def parts(script: str) -> tuple[dict, str]:
    """The project and the page's HTML that a script holds, which must be the
    only element in it."""
    assert re.findall(r"<.", script) == ["<s", "</"]
    held = re.fullmatch(r'<script>window\.drawn=(\{.*\});document\.getElementById\("root"\)\.innerHTML=(".*");window\.onclick=.*</script>', script, re.S)
    return json.loads(held[1]), json.loads(held[2])


def test_a_drawn_page_holds_its_cards_and_what_they_were_drawn_from(drawn):
    a, b, c, *_ = PROJECTS
    assert parts(drawn.script(a, [b, c])) == ({"project": a, "similar": [b, c]}, "<main><b>1</b><h2><i>2</i><i>3</i></main>")
    assert parts(drawn.script(a, [])) == ({"project": a, "similar": []}, "<main><b>1</b></main>")


def test_a_page_with_a_project_that_is_not_drawn_is_left_to_the_app(drawn):
    assert drawn.script({"share": 99}, []) == drawn.script(PROJECTS[0], [{"share": 99}]) == ""


def test_the_search_page_is_drawn_only_for_the_number_of_projects_it_says(drawn):
    assert drawn.search(len(PROJECTS)) == "<script>1</script>"
    assert drawn.search(len(PROJECTS) + 1) == ""


def test_pages_are_drawn_on_several_threads(drawn):
    asked = [(p, PROJECTS[:5]) for p in PROJECTS] * 25
    expected = [drawn.script(*x) for x in asked]
    with ThreadPoolExecutor(16) as pool:
        assert list(pool.map(lambda x: drawn.script(*x), asked)) == expected


def test_projects_are_written_for_drawing_as_a_search_for_everything_orders_them(index, tmp_path, monkeypatch):
    monkeypatch.setattr(prerender, "PROJECTS", tmp_path / "projects.jsonl")
    monkeypatch.setattr(corpus, "load", lambda: index.corpus)
    prerender.main()
    written = [json.loads(line) for line in prerender.PROJECTS.read_text().splitlines()]
    found = index.search("", n=30)
    assert len(written) == found.total
    assert written[:30] == [search.public(p) for p in found.results]
