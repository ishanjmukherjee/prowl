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


# The search the home page makes as it opens, as app logs it.
HOME = {"source": [], "discipline": [], "from": None, "to": None, "n": 20, "offset": 0, "total": 9, "weaker": 0, "all": False, "sort": "relevance", "verbatim": False, "results": ["surg-2020-1"], "ms": 3}


def ask(log, n: int, seq: int | None = 1, q: str = "", cause: str = "load", referrer: str | None = None, internal: bool = False, agent: str = AGENT, visit: str | None = "", **more) -> None:
    """Log a search of the nth visit, by default the one the home page makes."""
    who = visitors.request({"user-agent": agent, "x-client": "tz=UTC" + (f"&ref={referrer}" if referrer else "")}, f"10.0.0.{n}", None)
    log.put(f"visit-{n:04d}" if visit == "" else visit, "search", internal, agent, HOME | {"q": q, "seq": seq, "shown": (seq or 1) - 1 or None, "cause": cause} | more, who)


def click(log, n: int, seq: int = 1) -> None:
    log.put(f"visit-{n:04d}", "click", False, AGENT, {"project": "surg-2020-1", "on": "search", "seq": seq, "rank": 1}, visitors.request({"user-agent": AGENT}, f"10.0.0.{n}", None, "tz=UTC&lang=en"))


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


def passed(db) -> list[int]:
    return [data["visits"] for _, kind, _, _, data in rows(db) if kind == "passed"]


def held(monkeypatch, *asked: dict) -> list[bool]:
    """Whether a visit that asks for each of these first would be held."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    log = querylog.QueryLog()
    log.thread = object()  # as if it were logging
    for n, more in enumerate(asked):
        ask(log, n, **more)
    items = [log.queue.get_nowait() for _ in asked]
    out = log.hold(items)
    assert len(out) + len(log.held) == len(items)
    return [item not in out for item in items]


def test_only_a_page_opened_without_words_is_held(monkeypatch):
    passing = [
        {}, {"agent": AGENT + " Mobile"}, {"source": ["surg"]}, {"discipline": ["biology"]}, {"from": 2020, "to": 2021}, {"offset": 900, "results": []},
        {"all": True}, {"sort": "recent"}, {"verbatim": True},
    ]  # fmt: skip
    assert held(monkeypatch, *passing) == [True] * len(passing)
    logged = [
        {"q": "coral"}, {"q": "coral", "source": ["surg"]}, {"q": " "}, {"seq": 2}, {"shown": 1}, {"seq": None}, {"cause": "back"}, {"cause": "filter"},
        {"cause": None}, {"referrer": "www.google.com"}, {"internal": True}, {"visit": None},
    ]  # fmt: skip
    assert held(monkeypatch, *logged) == [False] * len(logged)


def test_an_event_in_the_same_batch_lets_the_search_go_first(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    log = querylog.QueryLog()
    log.thread = object()
    ask(log, 1), ask(log, 2), click(log, 2), ask(log, 3), log.seen("visit-0003", visitors.request({}, None, None)), ask(log, 2, 2)
    items = [log.queue.get_nowait() for _ in range(6)]
    assert log.hold([*items, None]) == items[1:]
    assert list(log.held) == ["visit-0001"] and log.stopping


def test_a_visit_that_does_something_is_logged_as_if_never_held(db, monkeypatch):
    def visits(log) -> list[tuple]:
        ask(log, 1)
        ask(log, 2)
        ask(log, 3, q="reef")
        ask(log, 4)
        wait(lambda: len(log.whole) + len(log.held) == 4)
        click(log, 2)
        log.seen("visit-0004", visitors.request({"user-agent": AGENT}, "10.0.0.4", None))
        ask(log, 4, 2, referrer="www.google.com")  # left, and followed a link back in the same tab
        ask(log, 1, 2, "coral", "type")
        ask(log, 1, 3, "coral", "page", offset=20)
        ask(log, 5, offset=900, results=[])
        ask(log, 5, 2, cause="page")  # which the site does itself, past the last page
        log.close()
        assert db.execute("SELECT bool_and(first = at) FROM visits JOIN (SELECT visit, min(at) AS at FROM events GROUP BY visit) e USING (visit)").fetchone() == (True,)
        out = rows(db), db.execute(f"SELECT visit, {', '.join(visitors.FIELDS)} FROM visits ORDER BY first").fetchall()
        db.execute("TRUNCATE events, visits")
        return out

    got = visits(querylog.QueryLog())
    monkeypatch.setattr(querylog, "passing", lambda row, visiting: False)
    assert got == visits(querylog.QueryLog())
    assert [(visit[-1], kind) for visit, kind, *_ in got[0]] == [("1", "search"), ("2", "search"), ("3", "search"), ("4", "search"), ("2", "click"), ("4", "search"), ("1", "search"), ("1", "search"), ("5", "search"), ("5", "search")]


def test_a_visit_that_does_nothing_more_is_only_counted(db, monkeypatch):
    monkeypatch.setattr(querylog, "HOLD", 0)
    log = querylog.QueryLog()
    for n in range(6):
        ask(log, n, agent=AGENT + " Mobile" if n == 3 else AGENT, **{"source": ["surg"]} if n > 3 else {})
    wait(lambda: sum(n for n, _ in log.passed.values()) == 6)
    assert stored(db) == ([], []) and not log.held and not log.whole
    # One that comes back is logged from there on.
    ask(log, 2, 2, "coral", "type")
    log.close()
    events = rows(db)
    assert sorted((data["device"], data["home"], data["visits"]) for _, kind, _, _, data in events if kind == "passed") == [("desktop", False, 2), ("desktop", True, 3), ("mobile", True, 1)]
    assert [(visit, data["seq"], data["shown"]) for visit, kind, _, _, data in events if kind == "search"] == [("visit-0002", 2, 1)]
    assert stored(db)[1] == ["visit-0002"]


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
        out = log.hold([item])
        assert not log.held and out in ([], [item])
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
    assert rows(db) == [] and stored(db)[1] == [] and not log.held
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


def test_the_crawlers_count_is_written_as_the_server_stops(db):
    log = querylog.QueryLog()
    does(log, 1), does(log, 2)
    log.close()
    assert [(visit, kind, ip, data["pages"]) for visit, kind, _, ip, data in rows(db)] == [(None, "crawled", None, 2)] and not log.thread.is_alive()


def test_the_counts_are_written_every_so_often(db, monkeypatch):
    monkeypatch.setattr(querylog, "HOLD", 0)
    log = querylog.QueryLog()
    ask(log, 1), ask(log, 2)
    wait(lambda: sum(n for n, _ in log.passed.values()) == 2)
    assert passed(db) == []
    monkeypatch.setattr(querylog, "TALLY", 0)
    ask(log, 3)
    wait(lambda: sum(passed(db)) == 3 and not log.passed)
    log.close()
    assert sum(passed(db)) == 3


@pytest.mark.parametrize("cut", [False, True])
def test_what_is_held_when_the_server_stops_is_written(db, monkeypatch, cut):
    """Also when the connection was lost since it was last used."""
    monkeypatch.setattr(querylog, "BATCH", 2)
    log = querylog.QueryLog()
    for n in range(EVENTS):
        ask(log, n)
    wait(lambda: len(log.held) == EVENTS)
    assert stored(db) == ([], [])
    log.passed = {("desktop", True): (7, querylog.datetime.now(querylog.UTC))}
    if cut:
        disconnect(db)
    log.close()
    assert [data.get("seq", data.get("visits")) for *_, data in rows(db)] == [1] * EVENTS + [7]
    assert stored(db)[1] == names(*range(EVENTS)) and not log.thread.is_alive()


def test_a_visit_another_server_logged_is_not_let_go(db, monkeypatch):
    """A deploy's two servers each get a part of visit 1, and visit 2 opened a
    project before this server started and the home page after."""
    one, other = querylog.QueryLog(), querylog.QueryLog()
    ask(one, 1)
    wait(lambda: one.held)
    click(other, 1)
    other.put("visit-0002", "project", False, AGENT, {"number": 1}, visitors.request({"user-agent": AGENT}, None, None))
    other.close()
    ask(one, 2), ask(one, 3)
    wait(lambda: len(one.held) == 3)
    monkeypatch.setattr(querylog, "HOLD", 0)
    click(one, 4)
    wait(lambda: not one.held)
    one.close()
    assert [(visit, kind) for visit, kind, *_ in rows(db) if visit in names(1, 2)] == [("visit-0001", "search"), ("visit-0001", "click"), ("visit-0002", "project"), ("visit-0002", "search")]
    assert passed(db) == [1]
    assert db.execute("SELECT count(*) FROM visits JOIN (SELECT visit, min(at) AS at FROM events GROUP BY visit) e USING (visit) WHERE first = at").fetchone() == (3,)


def test_no_more_than_so_many_are_held(db, monkeypatch):
    monkeypatch.setattr(querylog, "MAX_HELD", 3)
    log = querylog.QueryLog()
    for n in range(8):
        ask(log, n)
    wait(lambda: log.queue.empty() and len(log.held) == 3)
    log.close()
    assert stored(db)[1] == names(5, 6, 7) and passed(db) == [5]


def test_held_visits_outlast_a_lost_connection(db, monkeypatch, capsys):
    """The connection is lost as a held visit is written, and again as the
    visits let go are looked up: each is stored or counted once."""
    log = querylog.QueryLog()
    for n in range(EVENTS):
        ask(log, n)
    wait(lambda: len(log.held) == EVENTS)
    db.execute(CUT % LOST)
    click(log, 0)
    wait(lambda: len(stored(db)[0]) == 2)
    disconnect(db)
    monkeypatch.setattr(querylog, "HOLD", 0)
    click(log, EVENTS)
    wait(lambda: not log.held)
    log.close()
    assert capsys.readouterr().err.count("events to write") == 2
    assert [(visit, kind) for visit, kind, *_ in rows(db) if visit] == [("visit-0000", "search"), ("visit-0000", "click"), (f"visit-{EVENTS:04d}", "click")]
    assert passed(db) == [EVENTS - 1]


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
    log.passed = {("desktop", True): (7, querylog.datetime.now(querylog.UTC))}
    monkeypatch.setattr(querylog, "TALLY", 0)
    ask(log, 1)
    wait(lambda: lost and passed(db))
    log.close()
    assert passed(db) == [7]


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
