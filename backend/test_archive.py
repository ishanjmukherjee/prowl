"""Checks of how the query log's old page loads are archived (see archive).

Usage: uv run --with pytest pytest test_archive.py

They need a Postgres, as test_feedback's do, and are skipped without
TEST_DATABASE_URL.
"""

import json
import os
from datetime import UTC, date, datetime, timedelta

import pytest

import analytics
import archive
import feedback
import querylog

DAY = datetime(2026, 12, 20, 12, tzinfo=UTC)
DUE = DAY + timedelta(days=archive.KEEP + 1)


@pytest.fixture
def db():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    import psycopg

    drop = "DROP TABLE IF EXISTS events, visits, feedback, archive"
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(drop)
        for schema in (querylog.SCHEMA, feedback.SCHEMA, archive.SCHEMA):
            conn.execute(schema)
        analytics.made = False
        yield conn
        conn.execute(drop)
        analytics.made = False


def event(db, visit: str | None, kind: str = "search", at: datetime = DAY, **data) -> None:
    db.execute(querylog.EVENT_INSERT, (at, visit, kind, False, json.dumps(data), "10.0.0.1"))
    if visit:
        db.execute("INSERT INTO visits (visit, first, edge, screen) VALUES (%s, %s, false, '1919x992') ON CONFLICT DO NOTHING", (visit, at))


def run(now: datetime = DUE) -> list[date]:
    return archive.catch_up(os.environ["TEST_DATABASE_URL"], now)


def left(db, table: str = "events") -> list:
    return [v for (v,) in db.execute(f"SELECT visit FROM {table} ORDER BY visit").fetchall()]


def test_a_visit_that_only_opened_pages_moves_whole_and_reads_back_as_it_was(db, capsys, monkeypatch):
    event(db, "crawler-1", q="coral “reefs”\u2028\x85 é", cause="load", results=["surg-2020-001"])
    event(db, "crawler-1", "project", number=4)
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    querylog.export(None), querylog.export_visits(None)
    before = capsys.readouterr().out
    assert run() == [DAY.date()]
    assert left(db) == left(db, "visits") == []
    capsys.readouterr()
    after = [json.dumps(r, ensure_ascii=False) for table in ("events", "visits") for r in archive.read(db, table)]
    assert [json.loads(line) for line in after] == [json.loads(line) for line in before.rstrip("\n").split("\n")]


@pytest.mark.parametrize("does", [{"kind": "click"}, {"kind": "share"}, {"kind": "ask"}, {"cause": "type"}, {"kind": "expand", "at": DAY + timedelta(days=3)}])
def test_a_visit_that_did_something_stays_whole(db, does):
    event(db, "person-1", q="coral", cause="load")
    event(db, "person-1", **does)
    event(db, "crawler-1", q="coral", cause="load")
    before = analytics.read(os.environ["TEST_DATABASE_URL"], None)
    run()
    assert left(db) == ["person-1"] * 2 and left(db, "visits") == ["person-1"]
    assert analytics.read(os.environ["TEST_DATABASE_URL"], None) == before


def test_a_visit_that_left_feedback_stays(db):
    event(db, "person-1", q="coral", cause="load")
    db.execute("INSERT INTO feedback (response, created, updated, visit, internal, context) VALUES ('response-1', now(), now(), 'person-1', false, '{}')")
    run()
    assert left(db) == left(db, "visits") == ["person-1"]


def test_of_events_with_no_visit_only_page_loads_move(db):
    event(db, None, "project", number=4)
    event(db, None, q="coral")
    event(db, None, "crawled", pages=9)
    event(db, None, q="coral", cause="type")
    run()
    assert [k for (k,) in db.execute("SELECT kind FROM events ORDER BY id")] == ["crawled", "search"]


def test_only_days_that_are_over_long_enough_move_each_once(db):
    for days in (0, 2, 3):
        event(db, f"crawler-{days}", q="coral", cause="load", at=DAY + timedelta(days=days))
    assert run(DUE + timedelta(days=2)) == [DAY.date() + timedelta(days=d) for d in range(3)]
    assert left(db) == ["crawler-3"]
    assert run(DUE + timedelta(days=2)) == []
    assert [r["visit"] for r in archive.read(db, "events", since=date(2026, 12, 21))] == ["crawler-2"]
    assert [r["visit"] for r in archive.read(db, "events", until=date(2026, 12, 21))] == ["crawler-0"]


def test_nothing_leaves_the_log_when_its_copy_is_not_stored(db):
    import psycopg

    event(db, "crawler-1", q="coral", cause="load")
    db.execute("ALTER TABLE archive ADD CHECK (kept <> 'visits')")
    with pytest.raises(psycopg.Error):
        run()
    assert left(db) == left(db, "visits") == ["crawler-1"]
    assert list(archive.read(db, "events")) == []


def test_two_servers_do_not_archive_at_once(db):
    event(db, "crawler-1", q="coral", cause="load")
    db.execute("SELECT pg_advisory_lock(%s)", (archive.LOCK,))
    assert run() == [] and left(db) == ["crawler-1"]
    db.execute("SELECT pg_advisory_unlock(%s)", (archive.LOCK,))
    assert run() == [DAY.date()]


def test_an_empty_log_has_nothing_due(db):
    assert run() == []
