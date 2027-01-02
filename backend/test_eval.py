"""Checks of the ranking eval's arithmetic and bookkeeping (see eval_judge and eval_rank).

Usage: uv run --with pytest pytest test_eval.py
"""

import json

import numpy as np
import pytest
import torch

import eval_index
import eval_judge
import eval_rank
import search


def test_a_marginal_grade_counts_for_nothing():
    assert not eval_judge.relevant({"claude": 3, "gemini": 1})
    assert eval_judge.relevant({"claude": 2, "gemini": 3})
    assert not eval_judge.relevant({})
    assert eval_judge.gain({"claude": 1, "gemini": 1}) == 0
    assert eval_judge.gain({"claude": 2, "gemini": 3}) == 1.5


def test_one_judge_alone_decides_when_the_other_declined():
    assert eval_judge.relevant({"gemini": 2})
    assert eval_judge.gain({"gemini": 3}) == 2


def test_the_second_judge_grades_what_the_first_left_open():
    assert eval_judge.confirms("claude", "t001", "p", {})
    assert not eval_judge.confirms("gemini", "t001", "p", {})
    assert eval_judge.confirms("gemini", "t001", "p", {"claude": 2})
    assert eval_judge.confirms("gemini", "t001", "p", {"claude": 3})
    assert eval_judge.confirms("gemini", "t001", "p", {"claude": None})
    for settled in (0, 1):
        sampled = sum(eval_judge.confirms("gemini", "t001", f"p{n}", {"claude": settled}) for n in range(2000))
        assert 120 < sampled < 280
    assert eval_judge.awaited("t001", "p", {"claude": 2})
    assert not eval_judge.awaited("t001", "p", {"claude": 2, "gemini": 1})


def test_kappa_is_agreement_beyond_chance():
    assert eval_judge.kappa([(3, 2), (0, 1), (2, 3), (1, 0)]) == 1.0
    assert eval_judge.kappa([(3, 0), (0, 3), (2, 2), (1, 1)]) == 0.0


def test_projects_are_sorted_by_how_the_judges_left_them():
    have = {"t1": {"a": {"claude": 3, "gemini": 1}, "b": {"claude": 2, "gemini": 2}, "c": {"claude": 1, "gemini": 0}, "d": {"claude": 0}}}
    assert eval_judge.strata(have) == {"split": [("t1", "a")], "relevant": [("t1", "b")], "marginal": [("t1", "c")], "zero": [("t1", "d")]}


def test_sync_numbers_only_what_changed(tmp_path, monkeypatch):
    monkeypatch.setattr(eval_judge, "CORPUS", tmp_path / "corpus.jsonl")
    first = eval_judge.sync({"a": {"key": "1"}, "b": {"key": "2"}})
    assert [(r["id"], r["since"]) for r in first] == [("a", 1), ("b", 1)]
    # b shows something new, c is new, a is as it was.
    second = eval_judge.sync({"a": {"key": "1"}, "b": {"key": "9"}, "c": {"key": "3"}})
    assert [(r["id"], r["since"]) for r in second] == [("a", 1), ("b", 2), ("c", 2)]
    # Nothing changed: the file is left alone and no number is spent.
    assert eval_judge.sync({"a": {"key": "1"}, "b": {"key": "9"}, "c": {"key": "3"}}) == second
    # A project that is gone leaves the file.
    assert [r["id"] for r in eval_judge.sync({"a": {"key": "1"}})] == ["a"]
    assert [json.loads(line)["id"] for line in (tmp_path / "corpus.jsonl").open()] == ["a"]


def test_a_project_keeps_its_key_whichever_title_leads(monkeypatch):
    import search

    grant = {"source": "surg", "year": 2013, "title": "A proposal"}
    poster = {"source": "expo", "year": 2014, "title": "What was found", "abstract": "We found it."}

    def shown(title, records):
        monkeypatch.setattr(search, "public", lambda p: {"title": title, "made_title": None, "records": records})
        # The advisors are read from the project's own records, here in the order given.
        advisors = {"surg": person("Ann", "Lee"), "expo": person("Bo", "Diaz")}
        own = [{"id": x["source"], "source": x["source"], "kind": "paper", "year": n, "people": [advisors[x["source"]] | {"role": "advisor"}]} for n, x in enumerate(records)]
        return eval_judge.shown([{"id": "a", "cards": [], "records": own, "entries": []}])["a"]

    first, last = shown("A proposal", [grant, poster]), shown("What was found", [poster, grant])
    assert first["judge"] != last["judge"]
    assert first["key"] == last["key"]
    assert shown("What was found", [poster | {"abstract": "We found more."}, grant])["key"] != last["key"]


def test_ndcg_rewards_the_better_result_first():
    gain = {"a": 2.0, "b": 1.0}
    assert eval_rank.ndcg(["a", "b", "x"], gain, 10) == 1.0
    assert eval_rank.ndcg(["b", "a", "x"], gain, 10) < 1.0
    assert eval_rank.ndcg(["x", "y"], gain, 10) == 0.0
    assert eval_rank.ndcg(["a"], {}, 10) == 0.0


def test_recall_counts_only_the_top_k():
    assert eval_rank.recall(["a", "x", "b"], {"a", "b"}, 2) == 0.5
    assert eval_rank.recall(["a", "x", "b"], {"a", "b"}, 3) == 1.0


def person(first: str, last: str) -> dict:
    return {"first": first, "last": last}


def test_one_advisor_under_two_spellings_is_one():
    a, b, c, d = eval_rank.clusters([person("Ken", "Paller"), person("Kenneth", "Paller"), person("Mark", "Beeman"), person("", "Paller")])
    assert a == b == d != c


def test_a_bare_surname_two_advisors_share_joins_neither():
    a, b, c = eval_rank.clusters([person("Wei", "Chen"), person("Lin", "Chen"), person("", "Chen")])
    assert len({a, b, c}) == 3


def test_ten_results_from_one_lab_are_one_advisor():
    named = {"p1": {0}, "p2": {0}, "p3": {1}}
    assert eval_rank.people_recall(["p1", "p2", "x"], named, {0, 1}, 10) == 0.5
    assert eval_rank.people_recall(["p1", "p3"], named, {0, 1}, 10) == 1.0


def record(source: str, year: int, *students: tuple) -> dict:
    return {"source": source, "year": year, "people": [{"role": "student", "first": first, "last": last, **({"level": level[0]} if level else {})} for first, last, *level in students]}


def test_a_student_can_be_hired_until_they_have_likely_graduated():
    def hired(*records):
        return [s["last"] for s in eval_rank.enrolled({"records": records}, 2026, [person("Ken", "Olsen")])]

    assert hired(record("expo", 2025, ("Ann", "Lee"))) == ["Lee"]
    assert hired(record("expo", 2024, ("Ann", "Lee"))) == []
    # Whoever has written a thesis was a senior, under either form of their name.
    assert hired(record("expo", 2026, ("Kenneth", "Olsen"), ("Ann", "Olsen"))) == ["Olsen"]
    # A Leopold list gives the class year for the academic year it opens.
    assert hired(record("leopold", 2025, ("Ann", "Lee", "senior"), ("Bo", "Diaz", "junior"))) == ["Diaz"]
    assert hired(record("leopold", 2024, ("Cy", "Roy", "sophomore"), ("Bo", "Diaz", "junior"))) == ["Roy"]


def test_pooling_weighs_a_topic_by_its_students():
    row = lambda n, share: {"students": n, "forms": {f: {"students@20": share} for f in eval_rank.FORMS} if n else {}}
    assert eval_rank.pooled([row(9, 1.0), row(1, 0.0), row(0, None)], "students@20") == 0.9
    assert eval_rank.pooled([row(0, None)], "students@20") is None


def test_a_balanced_mean_counts_an_intent_once_however_many_topics_it_has():
    assert eval_rank.shares(["advisor", "advisor", "story"]) == [0.25, 0.25, 0.5]
    row = lambda intent, score: {"intent": intent, "forms": {f: {"R@20": score} for f in eval_rank.FORMS}}
    assert eval_rank.balanced([row("advisor", 1.0)] * 9 + [row("story", 0.0)], "R@20") == pytest.approx(0.5)


def test_randomization_sees_a_steady_gain_and_not_noise():
    assert eval_rank.randomization([0.1] * 20) < 0.01
    assert eval_rank.randomization([0.1, -0.1] * 10) == 1.0
    assert eval_rank.randomization([0.0] * 5) == 1.0


def test_separation_is_the_chance_an_answerable_query_scores_higher():
    assert eval_rank.separation([0.8, 0.7], [0.5, 0.4]) == 1.0
    assert eval_rank.separation([0.5], [0.5]) == 0.5
    assert eval_rank.separation([], [0.5]) is None


def test_a_query_is_embedded_once_across_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(eval_index, "CACHE", tmp_path / "work" / "embeddings.npz")
    asked = []

    def embed(query: str) -> np.ndarray:
        asked.append(query)
        return np.full(3, len(query), dtype=np.float32)

    # Two runs at once, each with a query of its own, keep each other's.
    first, second = eval_index.Kept(embed), eval_index.Kept(embed)
    assert first("sleep").tolist() == first("sleep").tolist() == [5, 5, 5]
    second("memory")
    first.save()
    second.save()
    assert asked == ["sleep", "memory"]
    third = eval_index.Kept(embed)
    assert (third("sleep").tolist(), third("memory").tolist()) == ([5, 5, 5], [6, 6, 6])
    assert asked == ["sleep", "memory"]
    # Those made with another model, code or library are not read, and the
    # next run writes the store anew.
    monkeypatch.setattr(eval_index, "MODEL", "another")
    fourth = eval_index.Kept(embed)
    assert fourth.vectors == {}
    fourth("sleep")
    fourth.save()
    assert list(eval_index.Kept(embed).vectors) == ["sleep"]


def test_scores_made_together_are_the_dense_sides_own(monkeypatch):
    rows = np.array([0, 0, 0, 1, 1, 2, 4, 4])  # project 3 has none
    rng = np.random.default_rng(0)
    dense = search.Dense.__new__(search.Dense)
    dense.size, dense.row_project = 5, rows
    dense.row_is_doc = np.array([True, True, False, True, False, True, False, False])
    dense.row_is_skills = np.array([False, False, True, False, False, False, False, False])
    dense.row_is_query = ~(dense.row_is_doc | dense.row_is_skills)
    dense.vecs = torch.from_numpy(rng.standard_normal((len(rows), 16)).astype(np.float16))
    dense.lengths = np.linalg.norm(dense.vecs.numpy().astype(np.float32), axis=1)
    dense.embed = lambda text: np.random.default_rng(len(text)).standard_normal(16).astype(np.float32)
    together = eval_index.Together(dense)
    together.prepare(["a", "bb", "ccc"])
    for text in ("a", "bb", "ccc", "one that was not prepared"):
        np.testing.assert_allclose(together(text), dense.scores(text), rtol=1e-5)
    before = together("a")
    monkeypatch.setattr(search, "W_QUERY", 2.0)
    assert not np.array_equal(together("a"), before)
    np.testing.assert_allclose(together("a"), dense.scores("a"), rtol=1e-5)
