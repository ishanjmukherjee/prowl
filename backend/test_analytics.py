"""Checks of what the analytics page counts (see analytics).

Usage: uv run --with pytest pytest test_analytics.py

The checks of what is read need a Postgres, as test_feedback's do, and are
skipped without TEST_DATABASE_URL.
"""

import json
import os
import random
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest

import analytics

T = datetime(2026, 11, 30, 18, 0, tzinfo=UTC)  # noon in Chicago


def at(seconds: float) -> datetime:
    return T + timedelta(seconds=seconds)


def search(visit, when, q, seq, shown=None, total=5, cause="type", device="desktop", internal=False):
    return {"at": at(when), "visit": visit, "kind": "search", "internal": internal, "data": {"q": q, "seq": seq, "shown": shown, "total": total, "cause": cause, "ms": 100 + seq, "device": device}}


def did(visit, when, kind, device="desktop", **data):
    return {"at": at(when), "visit": visit, "kind": kind, "internal": False, "data": {"device": device} | data}


def named(id):
    return {"title": f"Project {id}", "number": 7} if id else None


def summarize(events, responses, since, now, internal, named, page=1, who=None):
    """analytics.summarize of these events, given to it as analytics.summary does."""
    who, mine = who or {}, {}
    for i, e in enumerate(events):
        mine.setdefault(e["visit"], []).append({"id": i} | e)
    read = {id: (m, who.get(id)) for id, m in mine.items()}
    visits = [v for id in read if (v := analytics.digest(*read[id]))]
    return analytics.summarize(visits, responses, since, now, internal, named, page, lambda ids: {id: read[id] for id in ids})


def count(events, responses=(), since=None, internal=False):
    return summarize(sorted(events, key=lambda e: e["at"]), list(responses), since, at(3600), internal, named)


def typed(visit, start, word, first_seq=1, **more):
    """The searches of someone typing word a letter every 0.2 seconds."""
    return [search(visit, start + 0.2 * i, word[: i + 1], first_seq + i, shown=first_seq + i - 1 if i else None, **more) for i in range(len(word))]


def test_typing_is_one_search():
    [s] = analytics.settled(typed("v1", 0, "coral"))
    assert (s["q"], s["total"], s["clicks"]) == ("coral", 5, [])


def test_a_pause_settles_a_search_and_fast_retyping_does_not():
    events = typed("v1", 0, "cor") + [search("v1", 10, "cora", 4, shown=3), search("v1", 10.2, "coral", 5, shown=4), search("v1", 10.5, "corals", 6, shown=5)]
    assert [s["q"] for s in analytics.settled(events)] == ["cor", "corals"]


def test_a_search_never_on_screen_is_not_one():
    # "reef" was replaced before its results arrived: nothing names its seq as shown.
    events = [search("v1", 0, "coral", 1), search("v1", 5, "reef", 2, shown=1), search("v1", 5.1, "reefs", 3, shown=1)]
    assert [s["q"] for s in analytics.settled(events)] == ["coral", "reefs"]


def test_the_search_of_a_page_left_as_it_loaded_is_not_one():
    # The page's HTML asked for "reef", and the visitor went back to "coral" before the app ran.
    events = [search("v1", 0, "reef", 1, cause="load"), search("v1", 1, "coral", 2, cause="load"), did("v1", 9, "click", on="search", seq=2, rank=1, project="a")]
    assert [s["q"] for s in analytics.settled(events)] == ["coral"]
    assert count(events)["searches"] == count(events[1:])["searches"]


def test_a_search_sent_again_is_one():
    # The answer to 2 was lost on the way, so the page sent it again as 3.
    events = [search("v1", 0, "coral", 1), search("v1", 5, "reef", 2, shown=1), search("v1", 21, "reef", 3, shown=1), did("v1", 30, "click", project="p", on="search", seq=3, rank=1, link="page")]
    assert [(s["q"], s["clicks"]) for s in analytics.settled(events)] == [("coral", []), ("reef", [1])]


def test_a_click_settles_a_search_however_soon_the_next():
    events = [search("v1", 0, "coral", 1), did("v1", 0.5, "click", project="p", on="search", seq=1, rank=3, link="page"), search("v1", 1, "reef", 2, shown=1)]
    first, second = analytics.settled(events)
    assert (first["q"], first["clicks"]) == ("coral", [3]) and second["q"] == "reef"


def test_filters_and_pages_are_the_same_search_and_browsing_is_none():
    events = [
        search("v1", 0, "", 1, cause="load", total=7000),
        search("v1", 5, "Coral  Reefs", 2, shown=1),
        search("v1", 20, "coral reefs", 3, shown=2, cause="filter", total=0),
        search("v1", 40, "", 4, shown=3),
    ]
    [s] = analytics.settled(events)
    assert (s["q"], s["key"], s["total"]) == ("coral reefs", "coral reefs", 0)


def test_the_numbers():
    events = (
        typed("v1", 0, "coral")
        + [did("v1", 10, "click", project="a", on="search", seq=5, rank=1, link="page"), did("v1", 12, "click", project="a", on="search", seq=5, rank=1, link="surg")]
        + typed("v2", 100, "coral", device="mobile")
        + [search("v2", 130, "zzz", 6, shown=5, total=0, device="mobile"), did("v2", 140, "expand", device="mobile", project="b", on="search", seq=6, rank=2)]
        + [search("v3", 200, "", 1, cause="load")]  # opened a page and did nothing: read never returns such a visit alone
        + typed("bot", 300, "coral", device="bot")
        + typed("own", 400, "coral", internal=True)
    )
    got = count(events)
    assert (got["visits"], got["searches"]) == (3, 3)
    assert got["clicked"] == pytest.approx(1 / 3) and got["nothing"] == pytest.approx(1 / 3)
    assert got["devices"] == {"desktop": 2, "mobile": 1}
    assert [(q["q"], q["visits"], q["searches"], q["clicked"]) for q in got["queries"]] == [("coral", 2, 2, 1), ("zzz", 1, 1, 0)]
    assert [(q["q"], q["visits"]) for q in got["found_nothing"]] == [("zzz", 1)]
    assert got["opened"] == [{"number": 7, "title": "Project a", "visits": 1}]
    assert [r["clicks"] for r in got["ranks"]] == [2, 0, 0, 0]
    assert got["left"] == [{"source": "surg", "clicks": 1}]
    assert got["ms"] == 103
    assert sum(o["visits"] for o in got["over"]) == 3 and got["over"][-1]["at"] == "2026-11-30T00:00:00"
    assert [len(v["story"]) for v in got["recent"]] == [1, 3, 3]  # newest first; v3 only arrived at the home page
    assert got["recent"][0]["story"] == [{"at": at(200).isoformat(), "kind": "browse", "sources": [], "disciplines": [], "from": None, "to": None, "total": 5}]
    assert count(events, internal=True)["visits"] == 4
    assert json.dumps(got)


def test_a_visit_that_did_not_search_is_replayed():
    events = [
        did("v", 0, "project", project="a", number=7),
        did("v", 10, "click", project="a", on="project", seq=None, rank=None, link="surg"),
        did("v", 20, "click", project="b", on="similar", seq=None, rank=2, link="page"),
        did("v", 21, "project", project="b", number=7),
        search("v", 30, "", 1, cause="filter") | {"data": {"q": "", "seq": 1, "shown": None, "total": 40, "cause": "filter", "source": ["surg"], "discipline": ["economics"], "from": 2015, "to": 2015, "device": "desktop"}},
        search("v", 31, "", 2, shown=1, cause="page") | {"data": {"q": "", "seq": 2, "shown": 1, "total": 40, "cause": "page", "source": ["surg"], "discipline": ["economics"], "from": 2015, "to": 2015, "offset": 20, "device": "desktop"}},
    ]
    got = count(events)
    assert got["visits"] == 1 and got["searches"] == 0
    story = got["recent"][0]["story"]
    assert [t["kind"] for t in story] == ["project", "click", "click", "browse"]  # the page the similar click opened is told by the click; the page turn is the same browse
    assert story[0]["project"] == {"title": "Project a", "number": 7}
    assert story[3] | {"at": None} == {"at": None, "kind": "browse", "sources": ["surg"], "disciplines": ["Economics"], "from": 2015, "to": 2015, "total": 40}


def test_visits_are_replayed_a_page_at_a_time():
    events = [e for i in range(analytics.PAGE * 2 + 3) for e in typed(f"v{i}", 10 * i, "reef")]
    first, third = count(events), summarize(events, [], None, at(3600), False, named, page=3)
    assert (first["page"], first["pages"], len(first["recent"])) == (1, 3, analytics.PAGE)
    assert (third["page"], len(third["recent"])) == (3, 3)
    assert first["recent"][0]["at"] > first["recent"][-1]["at"] > third["recent"][0]["at"]
    assert summarize(events, [], None, at(3600), False, named, page=9)["page"] == 3
    assert summarize([], [], None, at(3600), False, named, page=2) | {"over": None} == summarize([], [], None, at(3600), False, named) | {"over": None}


def test_who_visited():
    import visitors

    iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1"
    headers = {"x-edge-key": "k", "cf-connecting-ip": "129.105.1.1", "x-edge-city": "Evanston", "x-edge-region": "Illinois", "x-edge-country": "US", "x-edge-asn": "103"}
    row = visitors.request(headers | {"user-agent": iphone, "x-client": "tz=America%2FChicago&ref=www.google.com"}, None, "k")
    events = typed("v1", 0, "coral") + typed("v2", 100, "reef")
    got = summarize(events, [], None, at(3600), False, named, who={"v1": row})
    by = {tuple(t["q"] for t in v["story"]): v for v in got["recent"]}
    assert by[("coral",)]["who"]["place"] == "Evanston, Illinois, US" and by[("reef",)]["who"] is None
    assert by[("coral",)]["started"] == at(0).isoformat()
    where = got["where"]
    assert (where["described"], where["campus"], where["unreferred"]) == (1, {"on": 1, "off": 0}, 0)
    assert where["networks"] == [{"name": "Northwestern University", "visits": 1}]
    assert where["browsers"] == [{"name": "Mobile Safari on iOS", "visits": 1}]
    assert where["referrers"] == [{"name": "www.google.com", "visits": 1}]
    assert json.dumps(got)


def test_a_crawler_cloudflare_knows_is_left_out():
    import visitors

    headers = {"x-edge-key": "k", "cf-connecting-ip": "66.249.66.1", "user-agent": "Mozilla/5.0 (Linux; Android 6.0.1) Chrome/131.0.0.0 Mobile Safari/537.36"}
    crawler = visitors.request(headers | {"x-edge-bot": "true"}, None, "k")
    person = visitors.request(headers | {"x-edge-bot": "false"}, None, "k")
    events = typed("v1", 0, "coral") + typed("v2", 100, "reef") + typed("v3", 200, "kelp")
    got = summarize(events, [], None, at(3600), False, named, who={"v1": crawler, "v2": person})
    assert got["visits"] == 2 and sorted(t["q"] for v in got["recent"] for t in v["story"]) == ["kelp", "reef"]


def test_a_search_nobody_clicked_on_needs_enough_visits():
    events = [e for i in range(analytics.UNCLICKED) for e in typed(f"v{i}", 100 * i, "reef")]
    assert [q["q"] for q in count(events)["unclicked"]] == ["reef"]
    assert count(events[:-4])["unclicked"] == []
    assert count(events + [did("v0", 50, "click", project="a", on="search", seq=4, rank=1, link="page")])["unclicked"] == []


def test_the_period_keeps_the_visits_that_reached_it():
    events = typed("old", -86400 * 3, "reef") + typed("new", 0, "coral")
    got = count(events, since=at(3600) - timedelta(days=1))
    assert got["visits"] == 1 and got["hourly"] and len(got["over"]) == 25
    week = count(events, since=at(3600) - timedelta(days=7))
    assert week["visits"] == 2 and not week["hourly"] and len(week["over"]) == 8


def test_what_became_of_the_question():
    events = (
        [search("a", 0, "coral", 1, cause="load"), did("a", 20, "ask", seq=1, cause="wait")]
        + [search("b", 0, "coral", 1, cause="load"), did("b", 20, "ask", seq=1, cause="back"), did("b", 25, "dismiss", seq=1, cause="back")]
        + [search("c", 0, "coral", 1, cause="load"), did("c", 20, "ask", seq=1, cause="back")]
    )
    responses = [
        {"id": 1, "visit": "a", "created": at(30), "found": "partly"},
        {"id": 2, "visit": "c", "created": at(5), "found": "yes"},  # before the question: the form's button, not an answer to it
    ]
    ask = count(events, responses)["ask"]
    assert {k: ask[k] for k in ("shown", "answered", "closed", "alone")} == {"shown": 3, "answered": 1, "closed": 1, "alone": 1}
    assert ask["causes"]["wait"]["answered"] == 1 and ask["causes"]["back"] == {"shown": 2, "answered": 0, "closed": 1, "alone": 1}
    assert ask["found"] == {"partly": 1}
    told = count(events, responses)["recent"]
    assert any(t["kind"] == "answer" and t["response"] == 1 for v in told for t in v["story"])


@pytest.fixture
def log(monkeypatch):
    """A connection to an empty log that summary reads, with nothing kept."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    import psycopg

    import feedback
    import querylog

    def clear():
        conn.execute("DROP TABLE IF EXISTS events, feedback, visits")
        analytics.kept.clear()
        analytics.made = False

    monkeypatch.setenv("DATABASE_URL", url)
    with psycopg.connect(url, autocommit=True) as conn:
        clear()
        conn.execute(querylog.SCHEMA)
        conn.execute(feedback.SCHEMA)
        try:
            yield conn
        finally:
            clear()


def store(conn, *events):
    for e in events:
        conn.execute("INSERT INTO events (at, visit, kind, internal, data) VALUES (%s, %s, %s, %s, %s)", (e["at"], e["visit"], e["kind"], e["internal"], json.dumps(e["data"] | {"results": ["x"]})))


def counted(page=1, internal=False):
    got = analytics.summary("all", internal, named, page)
    assert got is not None
    return got


def test_only_the_visits_that_did_something_are_read(log):
    from psycopg.rows import dict_row

    store(log, search("crawler", 0, "", 1, cause="load"), *typed("person", 10, "coral"), search("person", 5, "", 0, cause="load"), search(None, 20, "coral", 1))
    got = counted()
    assert (got["visits"], got["searches"]) == (1, 1) and set(analytics.kept) == {"person"}
    with log.cursor(row_factory=dict_row) as cur:
        events, row = analytics.read(cur, ["person"])["person"]
    assert len(events) == 6 and row is None and events[0]["data"]["cause"] == "load" and "results" not in events[0]["data"]
    assert analytics.summary("day", False, named)["visits"] == 0


def test_only_the_visits_that_changed_are_read_again(log, monkeypatch):
    import psycopg

    reads, read = [], analytics.read
    monkeypatch.setattr(analytics, "read", lambda conn, ids: reads.append(sorted(ids)) or read(conn, ids))
    monkeypatch.setattr(analytics, "PAGE", 1)  # replaying a visit reads it too, last

    def reread():
        reads.clear()
        got = counted()
        read_again = [id for ids in reads[:-1] for id in ids]
        analytics.kept.clear()
        assert got == counted()
        return read_again

    store(log, *typed("a", 0, "coral"), *typed("b", 100, "reef"), *typed("c", 200, "kelp"))
    assert reread() == ["a", "b", "c"]
    assert reread() == []
    store(log, did("a", 300, "click", project="p", on="search", seq=5, rank=1, link="page"))
    assert reread() == ["a"]
    # An event stored after later ones, by a transaction begun before them.
    with psycopg.connect(os.environ["DATABASE_URL"]) as late:
        store(late, did("b", 110, "click", project="p", on="search", seq=4, rank=1, link="page"))
        store(log, did("c", 400, "share", project="p"))
        assert reread() == ["c"]
    assert reread() == ["b"]
    log.execute("DELETE FROM events WHERE visit = 'a' AND kind = 'click'")
    store(log, did("a", 350, "click", project="p", on="search", seq=5, rank=1, link="surg"))
    assert reread() == ["a"]
    log.execute("INSERT INTO visits (visit, first, edge, city) VALUES ('a', now(), true, 'Evanston')")
    assert reread() == ["a"] and counted()["where"]["places"] == [{"name": "Evanston", "visits": 1}]
    log.execute("UPDATE visits SET referrer = 'example.org' WHERE visit = 'a'")
    assert reread() == ["a"] and counted()["where"]["referrers"] == [{"name": "example.org", "visits": 1}]
    log.execute("DELETE FROM events WHERE visit = 'c' AND kind = 'share'")
    assert reread() == ["c"]
    log.execute("DELETE FROM events WHERE visit = 'b'")
    assert reread() == [] and counted()["visits"] == 2
    with log.transaction():
        log.execute("UPDATE events SET internal = true WHERE visit = 'c'")
        log.execute("SELECT pg_stat_force_next_flush()")
    assert reread() == ["a", "c"] and counted()["visits"] == 1


def test_what_is_kept_changes_no_number(log):
    r = random.Random(3)
    for step in range(60):
        visit, when = f"v{r.randrange(12)}", r.choice([0, 0, r.uniform(0, 5000)])
        match r.randrange(8):
            case 0 | 1 | 2:
                store(log, *typed(visit, when, r.choice(["coral", "reef", "zzz"]), first_seq=step * 10, total=r.choice([0, 3, None]), device=r.choice(["desktop", "mobile", "bot"] if visit == "v1" else ["desktop"]), internal=visit == "v2"))
            case 3:
                store(log, did(visit, when, r.choice(["click", "expand", "share"]), project="p", on="search", seq=r.randrange(step * 10 + 1), rank=2, link="surg"))
            case 4:
                store(log, did(visit, when, r.choice(["ask", "dismiss"]), seq=1, cause="wait"))
            case 5:
                log.execute("INSERT INTO visits (visit, first, edge, bot, city) VALUES (%s, now(), true, %s, 'Evanston') ON CONFLICT (visit) DO UPDATE SET city = 'Chicago'", (visit, visit == "v3"))
            case 6:
                log.execute("INSERT INTO feedback (response, created, updated, visit, internal, found, context) VALUES (%s, %s, now(), %s, false, 'yes', '{}')", (f"response-{step}", at(when + 1), visit))
            case 7:
                table = r.choice(["events", "feedback"])
                log.execute(f"DELETE FROM {table} WHERE id = (SELECT max(id) FROM {table})")
        for internal in (False, True):
            got = json.dumps(counted(internal=internal))
            before, analytics.kept = analytics.kept, {}
            assert got == json.dumps(counted(internal=internal))
            analytics.kept = before


def test_what_is_kept_is_let_go(log, monkeypatch):
    monkeypatch.setattr(analytics, "KEEP", 0.3)
    store(log, *typed("a", 0, "coral"))
    counted()
    assert analytics.kept
    time.sleep(0.2)
    counted()
    time.sleep(0.2)
    assert analytics.kept
    time.sleep(0.3)
    assert not analytics.kept
    monkeypatch.setattr(analytics, "KEEP", 0)  # a read that takes longer than KEEP
    counted()
    time.sleep(0.1)
    assert not analytics.kept


def test_the_first_read_does_not_hold_up_the_writer(log):
    import psycopg

    store(log, *typed("a", 0, "coral"))
    with psycopg.connect(os.environ["DATABASE_URL"]) as other:
        other.execute("LOCK TABLE feedback")  # the read makes the tables, then waits here
        reading = threading.Thread(target=counted)
        reading.start()
        waiting = "SELECT count(*) FROM pg_locks JOIN pg_class ON oid = relation WHERE relname = 'feedback' AND NOT granted"
        while not log.execute(waiting).fetchone()[0]:
            time.sleep(0.01)
        log.execute("SET lock_timeout = '1s'")
        store(log, *typed("b", 0, "reef"))
    reading.join()


def test_nothing_is_read_without_a_database(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert analytics.summary("all", False, named) is None
    monkeypatch.setenv("DATABASE_URL", "postgresql://nobody@127.0.0.1:1/none")
    assert analytics.summary("all", False, named) is None


def test_a_bots_search_is_not_logged():
    import querylog

    log = querylog.QueryLog.__new__(querylog.QueryLog)
    log.thread, log.sha, log.queue, log.whole = object(), None, querylog.queue.Queue(10), querylog.OrderedDict()
    person = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15"
    for agent in (None, "", "Mozilla/5.0 (compatible; Googlebot/2.1)", "Mozilla/5.0 HeadlessChrome/130.0", "python-httpx/0.27"):
        log.put("abcdefgh12345678", "search", False, agent, {"q": "coral"})
    assert log.queue.empty()
    log.put("abcdefgh12345678", "search", False, person, {"q": "coral"})
    log.put("abcdefgh12345678", "project", False, "Mozilla/5.0 (compatible; Googlebot/2.1)", {"number": 1})
    rows = [row for row, _ in (log.queue.get_nowait(), log.queue.get_nowait())]
    assert [(row[2], json.loads(row[4])["device"]) for row in rows] == [("search", "desktop"), ("project", "bot")]
