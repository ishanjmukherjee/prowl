"""Checks of how the query log's writer stores a batch (see querylog).

Usage: uv run --with pytest pytest test_querylog.py

Most need a Postgres, as test_feedback's do, and are skipped without
TEST_DATABASE_URL.
"""

import os
import time

import pytest

import querylog
import visitors

AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15"
REFUSED = "\x00"  # Postgres takes no NUL, in text or in JSON
EVENTS = 6
LOST, DEADLOCK = "PERFORM pg_terminate_backend(pg_backend_pid())", "RAISE deadlock_detected"
# Does one of these as the first visit's row is written, and at no later one: a
# sequence keeps its count when the transaction is rolled back.
CUT = """
CREATE SEQUENCE cuts;
CREATE FUNCTION cut() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF nextval('cuts') = 1 THEN %s; END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER cut BEFORE INSERT ON visits FOR EACH ROW EXECUTE FUNCTION cut();
"""


@pytest.fixture
def db(monkeypatch):
    """A connection to the test database, holding the log's tables, empty."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    import psycopg

    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setattr(time, "sleep", lambda seconds, sleep=time.sleep: sleep(min(seconds, 0.05)))  # the writer's wait to try again
    drop = "DROP TABLE IF EXISTS events, visits; DROP FUNCTION IF EXISTS cut; DROP SEQUENCE IF EXISTS cuts"
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(drop)
        conn.execute(querylog.SCHEMA)
        yield conn
        conn.execute(drop)


def put(log, n: int, q: str = "coral", timezone: str = "UTC") -> None:
    who = visitors.request({"user-agent": AGENT}, "10.0.0.1", None) | {"timezone": timezone}
    log.put(f"visit-{n:04d}", "search", False, AGENT, {"q": q, "seq": n}, who)


def stored(db) -> tuple[list[int], list[str]]:
    """The seq of every event stored, and every visit with a row."""
    events = db.execute("SELECT (data->>'seq')::int FROM events ORDER BY id").fetchall()
    visits = db.execute("SELECT visit FROM visits ORDER BY visit").fetchall()
    return [seq for (seq,) in events], [visit for (visit,) in visits]


def settle(log, db) -> None:
    """Wait until every visit has a row, then stop the log."""
    end = time.monotonic() + 10
    while len(stored(db)[1]) < EVENTS and time.monotonic() < end:
        time.sleep(0.05)
    log.close()


def names(*numbers: int) -> list[str]:
    return [f"visit-{n:04d}" for n in numbers]


@pytest.mark.parametrize("refused", [None, 2])
def test_a_batch_cut_off_partway_is_stored_once(db, capsys, refused):
    """The connection is lost after the batch's events are written and before
    its visits' rows are, also while a refused event is being left out."""
    db.execute(CUT % LOST)
    log = querylog.QueryLog()
    for n in range(EVENTS):
        put(log, n, REFUSED if n == refused else "coral")
    settle(log, db)
    assert "events to write" in capsys.readouterr().err  # the connection was lost
    assert stored(db) == ([n for n in range(EVENTS) if n != refused], names(*range(EVENTS)))


def test_a_deadlock_as_the_server_stops_loses_nothing(db):
    db.execute(CUT % DEADLOCK)
    log = querylog.QueryLog()
    for n in range(EVENTS):
        put(log, n)
    log.close()
    assert stored(db) == (list(range(EVENTS)), names(*range(EVENTS)))


def test_a_batch_whose_commit_went_unanswered_is_stored_once(db, monkeypatch, capsys):
    import psycopg

    store, lost = querylog.QueryLog.store, []

    def unanswered(self, conn, events, visits):
        took = store(self, conn, events, visits)
        if events and not lost:
            lost.append(events)
            raise psycopg.OperationalError
        return took

    monkeypatch.setattr(querylog.QueryLog, "store", unanswered)
    log = querylog.QueryLog()
    for n in range(EVENTS):
        put(log, n)
    settle(log, db)
    assert lost and "events to write" in capsys.readouterr().err
    assert stored(db) == (list(range(EVENTS)), names(*range(EVENTS)))


def test_only_what_is_refused_is_dropped(db, capsys):
    log = querylog.QueryLog()
    for n in range(EVENTS):
        put(log, n, "secret" + REFUSED if n == 1 else "secret", "UTC" + REFUSED if n == 4 else "UTC")
    log.close()
    assert stored(db) == ([0, 2, 3, 4, 5], names(0, 1, 2, 3, 5))
    assert list(log.whole) == names(0, 1, 2, 3, 5)
    said = capsys.readouterr().err
    assert "dropped an event" in said and "dropped a visit" in said and "secret" not in said


def wait(until) -> None:
    end = time.monotonic() + 10
    while not until() and time.monotonic() < end:
        time.sleep(0.02)
    assert until()


def disconnect(db) -> None:
    """Cut every other connection to the database."""
    db.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE pid <> pg_backend_pid() AND datname = current_database()")


def rows(db) -> list[tuple]:
    """Every event, in the order the export gives, without its time."""
    return db.execute("SELECT visit, kind, internal, host(ip), data FROM events ORDER BY at, id").fetchall()


def pages(db) -> list[int]:
    return [data["pages"] for _, kind, _, _, data in rows(db) if kind == "crawled"]


# The crawler's, as it was in December 2026.
CRAWLER, VIEW = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36", "1919x992"


def does(log, n: int, kind: str = "search", cause: str | None = "load", agent: str = CRAWLER, view: str | None = VIEW, internal: bool = False, q: str = "coral") -> None:
    """Log something the nth visit does, by default what the crawler does."""
    who = visitors.request({"user-agent": agent, "x-client": "tz=America/Denver" + (f"&view={view}" if view else "")}, f"10.0.0.{n}", None)
    log.put(f"visit-{n:04d}", kind, internal, agent, {"q": q, "seq": 1, "cause": cause} if kind == "search" else {"cause": cause}, who)


def test_only_what_the_crawler_does_is_dropped(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    def dropped(**did) -> bool:
        log = querylog.QueryLog()
        log.thread = object()
        does(log, 1, **did)
        item = log.queue.get_nowait()
        out = log.keep([item])
        assert out in ([], [item])
        return not out

    assert all(dropped(**did) for did in ({}, {"q": ""}, {"kind": "project"}, {"kind": "ask", "cause": "wait"}, {"agent": CRAWLER.replace("159", "171")}))
    others = [
        {"view": "1920x992"}, {"view": None}, {"agent": AGENT}, {"agent": CRAWLER.replace("X11; Linux x86_64", "Windows NT 10.0; Win64; x64")},
        {"agent": CRAWLER + " Edg/159.0.0.0"}, {"internal": True},
        {"cause": "type"}, {"cause": "page"}, {"cause": "back"}, {"kind": "click"}, {"kind": "expand"}, {"kind": "share"}, {"kind": "dismiss"},
    ]  # fmt: skip
    assert not any(dropped(**did) for did in others)


def test_the_crawlers_pages_are_only_counted(db, monkeypatch):
    log = querylog.QueryLog()
    for n in range(4):
        does(log, n, q="" if n % 2 else "coral")
    does(log, 4, "project")
    does(log, 0, "ask", "wait")
    wait(lambda: log.crawled and log.crawled[0] == 5 and log.queue.empty())
    assert rows(db) == [] and stored(db)[1] == []
    monkeypatch.setattr(querylog, "TALLY", 0)
    does(log, 5)
    wait(lambda: rows(db))
    # A visitor with the same browser and window is logged once they do more.
    does(log, 6), does(log, 6, cause="type", q="reef"), does(log, 6, "click")
    log.seen("visit-0007", visitors.request({"user-agent": CRAWLER, "x-client": f"view={VIEW}"}, "10.0.0.7", None))
    log.close()
    got = rows(db)
    assert sum(data["pages"] for _, kind, _, _, data in got if kind == "crawled") == 7
    assert [(visit, kind) for visit, kind, *_ in got if visit] == [("visit-0006", "search"), ("visit-0006", "click")]
    assert stored(db)[1] == names(6, 7)


def test_a_page_someone_only_opens_is_logged_at_once(db):
    log = querylog.QueryLog()
    does(log, 1, agent=AGENT, view="402x674", q="")
    wait(lambda: rows(db))
    assert [(visit, kind, data["q"], data["cause"]) for visit, kind, _, _, data in rows(db)] == [("visit-0001", "search", "", "load")]
    assert stored(db)[1] == names(1)
    log.close()


@pytest.mark.parametrize("cut", [False, True])
def test_the_crawlers_count_is_written_as_the_server_stops(db, cut):
    """Also when the connection was lost since it was last used."""
    log = querylog.QueryLog()
    does(log, 1), does(log, 2)
    wait(lambda: log.crawled and log.crawled[0] == 2)
    if cut:
        disconnect(db)
    log.close()
    assert [(visit, kind, ip, data["pages"]) for visit, kind, _, ip, data in rows(db)] == [(None, "crawled", None, 2)] and not log.thread.is_alive()


def test_the_count_is_written_every_so_often(db, monkeypatch):
    log = querylog.QueryLog()
    does(log, 1), does(log, 2)
    wait(lambda: log.crawled and log.crawled[0] == 2)
    assert pages(db) == []
    monkeypatch.setattr(querylog, "TALLY", 0)
    does(log, 3)
    wait(lambda: sum(pages(db)) == 3 and not log.crawled)
    log.close()
    assert sum(pages(db)) == 3


def test_a_count_whose_commit_went_unanswered_is_stored_once(db, monkeypatch):
    import psycopg

    store, lost = querylog.QueryLog.store, []

    def unanswered(self, conn, events, visits):
        took = store(self, conn, events, visits)
        if events and not lost:
            lost.append(events)
            raise psycopg.OperationalError
        return took

    monkeypatch.setattr(querylog.QueryLog, "store", unanswered)
    log = querylog.QueryLog()
    for n in range(EVENTS):
        does(log, n)
    wait(lambda: log.crawled and log.crawled[0] == EVENTS)
    log.close()
    assert lost and pages(db) == [EVENTS]


def test_the_server_stops_while_the_queue_is_full(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(querylog, "MAX_QUEUE", 2)
    log = querylog.QueryLog()
    log.thread = object()  # a writer that takes nothing, as while the database cannot be reached
    for n in range(4):
        put(log, n)
    original, waits = log.queue.put, []
    monkeypatch.setattr(log.queue, "put", lambda item, timeout=None: waits.append(timeout) or original(item, False))  # waits for nothing
    log.close()
    assert waits == [5]
