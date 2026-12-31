"""Checks of how queries are embedded with the index's model (see query_vectors).

Usage: uv run --with pytest pytest test_query_vectors.py

Those of what is kept across restarts need a Postgres, as test_feedback's do,
and are skipped without TEST_DATABASE_URL.
"""

import os
import threading
import time

import httpx
import numpy as np
import pytest

import app
import query_vectors
import search
from query_vectors import DIM, OPENED, QueryVectors


class Asked:
    """Stands in for Voyage: a vector of its own for each text, or a failure."""

    def __init__(self) -> None:
        self.texts, self.down, self.slow = [], False, 0.0

    def __call__(self, text: str) -> np.ndarray:
        self.texts.append(text)
        time.sleep(self.slow)
        if self.down:
            raise httpx.ReadTimeout("no answer")
        v = np.random.default_rng(len(self.texts)).standard_normal(DIM)
        return (v / np.linalg.norm(v)).astype(np.float16)


@pytest.fixture
def ask() -> Asked:
    return Asked()


@pytest.fixture
def url():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    import psycopg

    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS query_vectors")
        yield url
        conn.execute("DROP TABLE IF EXISTS query_vectors")


def opened(value: bool, do):
    token = OPENED.set(value)
    try:
        return do()
    finally:
        OPENED.reset(token)


def test_a_text_is_sent_once(ask):
    vectors = QueryVectors(ask, None)
    assert vectors.kept("coral") is None
    assert vectors.ready("coral") and vectors.ready("coral")
    assert ask.texts == ["coral"] and vectors.kept("coral").dtype == np.float32


def test_searches_at_once_for_one_text_send_it_once(ask):
    ask.slow = 0.05
    vectors = QueryVectors(ask, None)
    threads = [threading.Thread(target=vectors.ready, args=("coral",)) for _ in range(8)]
    [t.start() for t in threads], [t.join() for t in threads]
    assert ask.texts == ["coral"]


def test_a_text_is_kept_across_restarts_as_it_was(ask, url):
    first, second = QueryVectors(ask, url), QueryVectors(ask, url)
    first.ready("coral")
    ask.down = True
    assert second.ready("coral") and ask.texts == ["coral"]
    np.testing.assert_array_equal(first.kept("coral"), second.kept("coral"))


def test_the_table_holds_no_query(ask, url):
    vectors = QueryVectors(ask, url)
    vectors.ready("ada lovelace")
    assert b"lovelace" not in vectors.run("SELECT key || vector FROM query_vectors", ())[0][0]


def test_after_a_failure_voyage_is_left_alone_for_a_while(ask, monkeypatch, capsys):
    vectors = QueryVectors(ask, None)
    vectors.ready("reef")
    ask.down = True
    assert not vectors.ready("coral") and not vectors.ready("kelp")
    assert ask.texts == ["reef", "coral"]
    assert vectors.ready("reef")  # what is kept needs no one
    said = capsys.readouterr().err
    assert "ReadTimeout" in said and "coral" not in said
    ask.down, vectors.rested = False, 0.0
    assert vectors.ready("coral")


def test_pages_opened_cannot_spend_what_people_type_with(ask, monkeypatch):
    monkeypatch.setattr(query_vectors, "DAILY", {True: 2, False: 1})
    vectors = QueryVectors(ask, None)
    assert [opened(True, lambda t=t: vectors.ready(t)) for t in "abc"] == [True, True, False]
    assert opened(False, lambda: vectors.ready("c")) and not opened(False, lambda: vectors.ready("d"))
    assert opened(True, lambda: vectors.ready("c"))  # kept by then, so free


def test_a_restart_does_not_begin_the_days_count_again(ask, url, monkeypatch):
    monkeypatch.setattr(query_vectors, "DAILY", {True: 2, False: 1})
    opened(True, lambda: QueryVectors(ask, url).ready("a"))
    again = QueryVectors(ask, url)
    assert [opened(True, lambda t=t: again.ready(t)) for t in "bc"] == [True, False]
    again.run("UPDATE query_vectors SET at = at - interval '1 day'", ())
    assert opened(True, lambda: QueryVectors(ask, url).ready("c"))


def test_a_database_that_is_down_stops_no_search(ask, capsys):
    vectors = QueryVectors(ask, "postgresql://nobody@127.0.0.1:1/none")
    start = time.monotonic()
    assert all(vectors.ready(t) for t in "abcdef")
    assert time.monotonic() - start < 2 and capsys.readouterr().err.count("from the database") == 1


def test_a_connection_lost_while_idle_is_made_again(ask, url):
    import psycopg

    vectors = QueryVectors(ask, url)
    vectors.ready("coral")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("SELECT pg_terminate_backend(%s)", (vectors.conn.info.backend_pid,))
    vectors.memory.clear()
    assert vectors.ready("coral") and ask.texts == ["coral"]


@pytest.mark.parametrize("answer", [{}, {"data": []}, {"data": [{"embedding": [1.0, 2.0]}]}, {"data": [{"embedding": [0.0] * DIM}]}, {"data": [{"embedding": None}]}])
def test_an_answer_that_is_no_embedding_is_refused(answer):
    voyage = query_vectors.Voyage("key")
    voyage.client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=answer)))
    with pytest.raises(ValueError):
        voyage("coral")


def test_a_refusal_never_prints_the_key_or_the_query(capsys):
    voyage = query_vectors.Voyage("secret-key")
    voyage.client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(401)), headers={"Authorization": "Bearer secret-key"})
    assert not QueryVectors(voyage, None).ready("ada lovelace")
    said = capsys.readouterr().err
    assert "401" in said and "secret-key" not in said and "lovelace" not in said


def test_only_scores_that_will_stand_are_kept(index, monkeypatch):
    ready = {"now": False}
    monkeypatch.setattr(index.dense, "ready", lambda text: ready["now"], raising=False)
    index.kept_scores.cache_clear()
    index.scores("coral reefs")
    assert index.kept_scores.cache_info().currsize == 0
    ready["now"] = True
    assert index.scores("coral reefs") is index.scores("coral reefs")
    index.kept_scores.cache_clear()


def test_the_dense_side_reads_the_large_embedding_where_there_is_one(ask):
    import torch

    dense = search.Dense.__new__(search.Dense)
    dense.size, dense.row_project = 3, np.array([0, 1, 2])
    dense.row_is_doc = np.ones(3, dtype=bool)
    dense.row_is_skills = dense.row_is_query = np.zeros(3, dtype=bool)
    dense.vecs = torch.from_numpy(np.random.default_rng(9).standard_normal((3, DIM)).astype(np.float16))
    dense.lengths = np.linalg.norm(dense.vecs.numpy().astype(np.float32), axis=1)
    dense.embed = lambda text: np.eye(1, DIM, dtype=np.float32)[0]
    small = dense.scores("coral")
    dense.large = QueryVectors(ask, None)
    assert dense.embedder("coral") == search.QUERY_MODEL
    np.testing.assert_array_equal(dense.scores("coral"), small)
    assert dense.ready("coral") and dense.embedder("coral") == search.INDEX_MODEL
    assert not np.allclose(dense.scores("coral"), small)


@pytest.mark.parametrize(
    ("path", "cause", "counts_as_opened"),
    [("/api/site/search", "load", True), ("/api/site/search", None, True), ("/api/site/search", "nonsense", True), ("/api/site/search", "type", False), ("/api/site/search", "spelling", False), ("/api/search", None, False)],
)
def test_which_searches_count_as_opened(index, monkeypatch, path, cause, counts_as_opened):
    from fastapi.testclient import TestClient

    seen = []
    monkeypatch.setattr(index.dense, "ready", lambda text: seen.append(OPENED.get()) or True, raising=False)
    monkeypatch.setattr(app.app.state, "index", index, raising=False)
    monkeypatch.setattr(app, "log", lambda *a: None)
    answer = TestClient(app.app).get(path, params={"q": "coral"}, headers={"X-Cause": cause} if cause else {})
    assert answer.status_code == 200 and set(seen) == {counts_as_opened}
    assert OPENED.get() is True
