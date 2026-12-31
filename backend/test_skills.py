"""Checks of the skills listed for each project (pipeline.skills): what the
reader is given, the row they make in the index (pipeline.projects.rows), what
they do to a project's dense score, and that no result shows them.

Usage: uv run --with pytest python -m pytest test_skills.py
"""

import json

import numpy as np

import search
from pipeline import skills
from pipeline.projects import DATA_DIR, SKILLS, rows


def project(**changes) -> dict:
    card = {"title": "Sleep in flies", "gloss": "Flies sleep.", "fields": [], "concepts": [], "acronyms": {}, "queries": ["fly sleep"]}
    return {
        "id": "a",
        "title": "Sleep in flies",
        "made_title": None,
        "records": [{"id": "a", "source": "surg", "year": 2020}],
        "entries": [{"abstract": "Short."}, {"abstract": "The longer\nabstract."}],
        "cards": [{"owner": "a", "card": card, "body": "The longer abstract.", "gloss": "Flies sleep."}],
        "skills": ["fly genetics", "behavior assays"],
        **changes,
    }


def test_the_reader_is_given_the_longest_abstract_whole():
    assert skills.text(project()) == "Title: Sleep in flies\nSources: surg 2020\nAbstract: The longer abstract."
    assert skills.text(project(entries=[])) is None


def test_a_project_with_skills_has_one_row_for_them():
    assert [r for r in rows(project()) if r[1] == "skills"] == [("a", "skills", "Sleep in flies\nSkills: fly genetics; behavior assays")]
    assert not [r for r in rows(project(skills=[])) if r[1] == "skills"]


def test_skills_can_only_raise_a_dense_score():
    dense = search.Dense.__new__(search.Dense)
    dense.size, dense.row_project = 3, np.array([0, 1, 0, 1, 2])
    dense.row_is_doc = np.array([True, True, False, False, False])
    dense.row_is_skills = np.array([False, False, True, True, False])
    dense.row_is_query = np.array([False, False, False, False, True])
    scores = dense.weighed(*dense.best(np.array([0.3, 0.5, 0.6, 0.2, 0.5])))
    np.testing.assert_allclose(scores, [search.W_SKILLS * 0.6, search.W_DOC * 0.5, search.W_QUERY * 0.5])


def test_every_line_is_a_short_list_of_phrases():
    lines = [json.loads(line) for line in (DATA_DIR / SKILLS).open()]
    assert len({x["id"] for x in lines}) == len(lines)
    for x in lines:
        assert set(x) == {"id", "key", "skills", "model"}
        assert len(x["skills"]) <= 12, x["id"]
        assert all(s == s.strip() and 0 < len(s) <= 200 for s in x["skills"]), x["id"]


def test_no_result_shows_skills():
    import corpus

    p = next(p for p in corpus.load().projects if p["skills"])
    assert "skills" in p and "skills" not in json.dumps(search.public(p))
