"""Checks of what the analytics page counts (see analytics).

Usage: uv run --with pytest pytest test_analytics.py

The check of what is read needs a Postgres, as test_feedback's do, and is
skipped without TEST_DATABASE_URL.
"""

import json
import os
from datetime import UTC, datetime, timedelta

import pytest

import analytics
import querylog

T = datetime(2026, 11, 30, 18, 0, tzinfo=UTC)  # noon in Chicago


def at(seconds: float) -> datetime:
    return T + timedelta(seconds=seconds)


def search(visit, when, q, seq, shown=None, total=5, cause="type", device="desktop", internal=False):
    return {"at": at(when), "visit": visit, "kind": "search", "internal": internal, "data": {"q": q, "seq": seq, "shown": shown, "total": total, "cause": cause, "ms": 100 + seq, "device": device}}


def did(visit, when, kind, device="desktop", **data):
    return {"at": at(when), "visit": visit, "kind": kind, "internal": False, "data": {"device": device} | data}


def named(id):
    return {"title": f"Project {id}", "number": 7} if id else None


def count(events, responses=(), since=None, internal=False):
    return analytics.summarize(sorted(events, key=lambda e: e["at"]), list(responses), since, at(3600), internal, named)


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
    first, third = count(events), analytics.summarize(events, [], None, at(3600), False, named, page=3)
    assert (first["page"], first["pages"], len(first["recent"])) == (1, 3, analytics.PAGE)
    assert (third["page"], len(third["recent"])) == (3, 3)
    assert first["recent"][0]["at"] > first["recent"][-1]["at"] > third["recent"][0]["at"]
    assert analytics.summarize(events, [], None, at(3600), False, named, page=9)["page"] == 3
    assert analytics.summarize([], [], None, at(3600), False, named, page=2) | {"over": None} == analytics.summarize([], [], None, at(3600), False, named) | {"over": None}


def test_who_visited():
    import visitors

    iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1"
    headers = {"x-edge-key": "k", "cf-connecting-ip": "129.105.1.1", "x-edge-city": "Evanston", "x-edge-region": "Illinois", "x-edge-country": "US", "x-edge-asn": "103"}
    row = visitors.request(headers | {"user-agent": iphone, "x-client": "tz=America%2FChicago&ref=www.google.com"}, None, "k")
    events = typed("v1", 0, "coral") + typed("v2", 100, "reef")
    got = analytics.summarize(events, [], None, at(3600), False, named, who={"v1": row})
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
    got = analytics.summarize(events, [], None, at(3600), False, named, who={"v1": crawler, "v2": person})
    assert got["visits"] == 2 and sorted(t["q"] for v in got["recent"] for t in v["story"]) == ["kelp", "reef"]


LINUX = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
CRAWLER = {"user_agent": LINUX, "screen": "1920x1080@1", "view": "1919x992", "asn": 3257}
VPN = {"user_agent": LINUX, "screen": "1920x1080@1", "view": "1905x940", "asn": 9009}


def moved(visit, when):
    """A link past the last page of results opened, and the site's move to the last."""
    first, last = search(visit, when, "coral", 1, cause="load"), search(visit, when + 0.4, "coral", 2, cause="page")
    first["data"]["offset"], last["data"]["offset"] = 150, 0
    return [first, last]


def left_open(visit, when):
    return [search(visit, when, "coral", 1, cause="load"), did(visit, when + 20, "ask", seq=1, cause="wait")]


def weigh(events, who, responses=()):
    got = analytics.summarize(sorted(events, key=lambda e: e["at"]), list(responses), None, at(3600), False, named, who=who)
    assert json.dumps(got)
    return got["visits"], {k: n for k, n in got["aside"].items() if k != "signs" and n}, {k: n for k, n in got["aside"]["signs"].items() if n}


def test_a_visit_that_did_nothing_and_looks_like_a_crawlers_is_set_aside():
    home = CRAWLER | {"asn": 7922}
    assert weigh(moved("a", 0) + left_open("b", 100) + left_open("c", 200), {"a": CRAWLER, "b": home, "c": VPN}) == (0, {"automated": 3}, {"browser": 2, "network": 2})
    assert weigh(left_open("a", 0), {"a": home | {"view": "1905x940"}})[:2] == (1, {})
    assert weigh(left_open("before", 0), {})[:2] == (1, {})  # no row of the visits table to weigh


def test_a_visit_that_did_something_is_counted_wherever_it_came_from():
    # An agent driving a browser in a cloud looks like this too.
    assert weigh(typed("vpn", 0, "reef") + typed("cloud", 100, "reef"), {"vpn": VPN, "cloud": CRAWLER})[:2] == (2, {})


def test_feedback_is_something_done():
    answer = {"id": 1, "visit": "a", "created": at(30), "found": "yes"}
    assert weigh(left_open("a", 0), {"a": VPN})[1] == {"automated": 1}
    assert weigh(left_open("a", 0), {"a": VPN}, [answer])[:2] == (1, {})


def test_a_page_the_site_turned_itself_is_not_something_done():
    assert weigh(moved("a", 0), {})[:2] == (0, {"opened": 1})
    assert weigh(moved("a", 0) + [did("a", 9, "click", project="p", on="search", seq=2, rank=1, link="page")], {})[:2] == (1, {})
    first, second = search("b", 0, "coral", 1, cause="load", total=50), search("b", 5, "coral", 2, shown=1, cause="page", total=50)
    first["data"]["offset"], second["data"]["offset"] = 0, 30
    assert weigh([first, second], {})[:2] == (1, {})


def test_the_user_agent_is_read_again():
    # Logged under an older list of words, the one as a person's and the other as a bot's.
    who = {"scrapy": {"user_agent": "Scrapy/2.13 (+https://scrapy.org)"}, "cubot": {"user_agent": CUBOT}}
    assert weigh(typed("scrapy", 0, "reef") + typed("cubot", 100, "reef", device="bot"), who)[:2] == (1, {"declared": 1})


CUBOT = "Mozilla/5.0 (Linux; Android 11; CUBOT NOTE 20) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"


@pytest.mark.parametrize(
    "agent, device",
    [
        ("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GoogleOther) Chrome/131.0.0.0 Safari/537.36", "bot"),
        (LINUX + " Chrome-Lighthouse", "bot"),
        ("Scrapy/2.13 (+https://scrapy.org)", "bot"),
        ("Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)", "bot"),
        (CUBOT, "mobile"),
        (CUBOT + " (compatible; Googlebot/2.1)", "bot"),
        ("Claude-User (claude-code/2.1.0; +https://support.anthropic.com/)", "desktop"),  # fetches for someone, so its searches are logged
        (LINUX, "desktop"),
    ],
)
def test_the_device_a_user_agent_names(agent, device):
    assert querylog.device(agent) == device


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


def test_only_the_visits_that_did_something_are_read():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    import psycopg

    def clear():
        with psycopg.connect(url) as conn:
            conn.execute("DROP TABLE IF EXISTS events")
            conn.execute("DROP TABLE IF EXISTS feedback")

    clear()
    analytics.made = False
    try:
        with psycopg.connect(url) as conn:
            conn.execute(querylog.SCHEMA)
            rows = [search("crawler", 0, "", 1, cause="load")] + typed("person", 10, "coral") + [search("person", 5, "", 0, cause="load")] + [search(None, 20, "coral", 1)]
            for e in rows:
                conn.execute("INSERT INTO events (at, visit, kind, internal, data) VALUES (%s, %s, %s, %s, %s)", (e["at"], e["visit"], e["kind"], e["internal"], json.dumps(e["data"] | {"results": ["x"]})))
        events, responses, who = analytics.read(url, None)
        assert {e["visit"] for e in events} == {"person"} and len(events) == 6 and responses == [] and who == {}
        assert events[0]["data"]["cause"] == "load" and "results" not in events[0]["data"]
        assert analytics.read(url, at(3600)) == ([], [], {})
        assert analytics.summarize(events, responses, None, at(3600), False, named)["searches"] == 1
    finally:
        clear()
        analytics.made = False


def test_nothing_is_read_without_a_database():
    assert analytics.read(None, None) is None
    assert analytics.read("postgresql://nobody@127.0.0.1:1/none", None) is None


def test_a_bots_search_is_not_logged():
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
