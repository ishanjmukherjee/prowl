"""Checks of what the query log keeps of who a visit is (see visitors).

Usage: uv run --with pytest pytest test_visitors.py

The check of what is written needs a Postgres, as test_feedback's do, and is
skipped without TEST_DATABASE_URL.
"""

import os

import pytest

import querylog
import visitors

KEY = "the-edge-key"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1"
CLIENT = "tz=America%2FChicago&lang=en-US&screen=390x844%403&view=390x664&ref=www.google.com"


def through_cloudflare(**more) -> dict:
    return {
        "x-edge-key": KEY,
        "cf-connecting-ip": "129.105.12.34",
        "x-forwarded-for": "172.70.1.1",
        "user-agent": IPHONE,
        "x-edge-city": "Evanston",
        "x-edge-region": "Illinois",
        "x-edge-region-code": "IL",
        "x-edge-country": "US",
        "x-edge-continent": "NA",
        "x-edge-postal": "60208",
        "x-edge-lat": "42.05",
        "x-edge-lon": "-87.68",
        "x-edge-timezone": "America/Chicago",
        "x-edge-asn": "103",
        "x-client": CLIENT,
    } | more


def test_a_request_through_cloudflare():
    got = visitors.request(through_cloudflare(), "10.0.0.1", KEY)
    assert set(got) == set(visitors.FIELDS)
    assert (got["ip"], got["edge"], got["city"], got["country"], got["asn"], got["latitude"]) == ("129.105.12.34", True, "Evanston", "US", 103, 42.05)
    assert (got["timezone"], got["language"], got["screen"], got["view"], got["referrer"]) == (
        "America/Chicago",
        "en-US",
        "390x844@3",
        "390x664",
        "www.google.com",
    )


def test_without_the_key_cloudflares_headers_are_not_believed():
    for key in (None, "another-key"):
        got = visitors.request(through_cloudflare(**{"x-real-ip": "203.0.113.9"}), "10.0.0.1", key)
        assert (got["ip"], got["edge"], got["city"], got["asn"]) == ("203.0.113.9", False, None, None)
    sent = through_cloudflare(**{"x-edge-key": "wrong"})
    assert visitors.request(sent, "10.0.0.1", KEY)["ip"] == "172.70.1.1"
    assert visitors.request({"x-forwarded-for": "not an address"}, "10.0.0.1", KEY)["ip"] == "10.0.0.1"


def test_a_city_in_utf8_is_read_as_such():
    sent = through_cloudflare(**{"x-edge-city": "São Paulo".encode().decode("latin-1")})
    assert visitors.request(sent, None, KEY)["city"] == "São Paulo"


def test_only_well_formed_browser_fields_are_kept():
    bad = "tz=../../etc&lang=<script>&screen=big&view=1x1&ref=Evil.COM%2Fpath"
    assert visitors.client(bad) == {"timezone": None, "language": None, "screen": None, "view": "1x1", "referrer": None}
    assert visitors.client("ref=Mail.Google.com")["referrer"] == "mail.google.com"
    assert visitors.client(None) == visitors.client(12) == dict.fromkeys(visitors.CLIENT)
    # A report's client field stands in for the header, which a beacon cannot send.
    assert visitors.request({}, None, KEY, sent="tz=Asia%2FKolkata")["timezone"] == "Asia/Kolkata"


def test_a_visit_is_described():
    row = visitors.request(through_cloudflare(), None, KEY)
    got = visitors.describe(row)
    assert got["place"] == "Evanston, Illinois, US" and got["campus"] is True and got["network"] == "Northwestern University"
    assert (got["browser"], got["os"], got["device"]) == ("Mobile Safari 18", "iOS 18.2", "iPhone")
    assert (got["timezone"], got["timezone_from"]) == ("America/Chicago", "browser")
    assert visitors.describe(row | {"timezone": None})["timezone_from"] == "address"
    assert visitors.describe(None) is None


PIXEL = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
PIXEL_HINTS = {
    "sec-ch-ua-platform": '"Android"',
    "sec-ch-ua-platform-version": '"14.0.0"',
    "sec-ch-ua-model": '"Pixel 8"',
    "sec-ch-ua-full-version-list": '"Google Chrome";v="131.0.6778.86", "Chromium";v="131.0.6778.86", "Not_A Brand";v="24.0.0.0"',
}


def test_client_hints_say_what_the_user_agent_does_not():
    row = visitors.request(through_cloudflare(**{"user-agent": PIXEL}, **PIXEL_HINTS), None, KEY)
    assert (row["platform"], row["platform_version"], row["model"]) == ("Android", "14.0.0", "Pixel 8")
    got = visitors.describe(row)
    assert (got["browser"], got["os"], got["device"]) == ("Chrome Mobile 131", "Android 14", "Pixel 8")
    # Without them, the frozen User-Agent is all there is.
    bare = visitors.describe(visitors.request(through_cloudflare(**{"user-agent": PIXEL}), None, KEY))
    assert bare["os"] == "Android 10" and bare["device"] != "Pixel 8"
    # A Mac's real version, Windows 11 and Brave, which its User-Agent calls Chrome.
    mac = {"user-agent": MAC, "sec-ch-ua-platform": '"macOS"', "sec-ch-ua-platform-version": '"15.2.0"', "sec-ch-ua": '"Brave";v="131", "Chromium";v="131", "Not_A Brand";v="24"'}
    got = visitors.describe(visitors.request(mac, None, KEY))
    assert (got["browser"], got["os"]) == ("Brave 131", "macOS 15.2")
    assert visitors.hinted("Windows", "15.0.0") == "Windows 11" and visitors.hinted("Windows", "10.0.0") == "Windows 10"
    assert visitors.hinted("macOS", "²") is None  # a digit to isdigit(), but not to int()
    assert visitors.hinted("Windows", "0.3.0") is None and visitors.hinted("Linux", "") is None
    # A computer reports an empty model.
    assert visitors.request({"sec-ch-ua-model": '""'}, None, KEY)["model"] is None
    # Safari names the Mac as macOS too, if not its version.
    assert visitors.software(MAC.replace("Chrome/131.0.0.0 Safari", "Version/18.2 Safari"))[1] == "macOS 10.15"


def test_what_looks_like_a_crawlers():
    linux = {"user_agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/159.0.0.0 Safari/537.36", "screen": "1920x1080@1", "view": "1919x992", "asn": 3257}
    assert visitors.signals(linux) == ["browser", "network"]
    assert visitors.signals(linux | {"user_agent": linux["user_agent"].replace("159", "163"), "asn": None}) == ["browser"]
    assert visitors.signals(linux | {"view": "1920x1080", "asn": 7922}) == ["browser"]
    assert visitors.signals(linux | {"view": "1905x940"}) == ["network"]
    phone = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) Mobile/15E148 Safari/604.1"
    assert visitors.signals({"user_agent": phone, "screen": "402x874@3", "view": "402x874", "asn": 21928}) == []
    assert visitors.signals({"asn": 13335}) == []  # Cloudflare, which iCloud Private Relay uses
    assert visitors.signals(None) == visitors.signals({}) == []


def test_cloudflares_bot_flag_is_believed_only_beside_the_key():
    assert visitors.request(through_cloudflare(**{"x-edge-bot": "true"}), None, KEY)["bot"] is True
    assert visitors.request(through_cloudflare(**{"x-edge-bot": "false"}), None, KEY)["bot"] is False
    assert visitors.request(through_cloudflare(), None, KEY)["bot"] is None
    assert visitors.request(through_cloudflare(**{"x-edge-bot": "true"}), None, "another-key")["bot"] is None


def test_northwesterns_network():
    assert visitors.on_campus("165.124.3.4", None) and visitors.on_campus("199.74.100.1", None)
    assert visitors.on_campus("2001:db8::1", 103)  # an address of AS103's, which no IPv4 block holds
    assert visitors.on_campus("73.1.2.3", 7922) is False
    assert visitors.on_campus(None, None) is None


def test_the_writer_keeps_addresses_and_one_row_a_visit():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    import psycopg
    from psycopg.rows import dict_row

    def clear():
        with psycopg.connect(url) as conn:
            conn.execute("DROP TABLE IF EXISTS events")
            conn.execute("DROP TABLE IF EXISTS visits")

    clear()
    old = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        log = querylog.QueryLog()
        first = visitors.request(through_cloudflare(**{"x-client": ""}), None, KEY)  # a request without the browser's fields
        later = visitors.request(through_cloudflare(**{"cf-connecting-ip": "73.1.2.3", "x-edge-city": "Chicago", "x-edge-bot": "false"}, **PIXEL_HINTS), None, KEY)
        log.put("abcdefgh12345678", "search", False, IPHONE, {"q": "coral"}, first)
        log.put("abcdefgh12345678", "click", False, IPHONE, {"project": "a"}, later)
        log.seen("abcdefgh12345678", later)
        log.close()
        with psycopg.connect(url, row_factory=dict_row) as conn:
            events = conn.execute("SELECT kind, host(ip) AS ip FROM events ORDER BY id").fetchall()
            rows = conn.execute("SELECT * FROM visits").fetchall()
        assert events == [{"kind": "search", "ip": "129.105.12.34"}, {"kind": "click", "ip": "73.1.2.3"}]
        assert len(rows) == 1
        row = rows[0]
        # The first request's address and place stand; the browser's fields come from the later one.
        assert (str(row["ip"]), row["city"], row["timezone"], row["referrer"]) == ("129.105.12.34", "Evanston", "America/Chicago", "www.google.com")
        # The hints fill in too; whether Cloudflare knew a bot is the first request's.
        assert (row["bot"], row["model"], row["platform_version"]) == (None, "Pixel 8", "14.0.0")
        assert "abcdefgh12345678" in log.whole
    finally:
        if old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = old
        clear()


def test_a_visit_known_whole_is_not_queued_again():
    log = querylog.QueryLog.__new__(querylog.QueryLog)
    log.thread, log.sha, log.queue, log.whole = object(), None, querylog.queue.Queue(10), querylog.OrderedDict()
    who = visitors.request(through_cloudflare(), None, KEY)
    log.put("abcdefgh12345678", "search", False, IPHONE, {"q": "coral"}, who)
    log.whole["abcdefgh12345678"] = None
    log.put("abcdefgh12345678", "search", False, IPHONE, {"q": "coral reef"}, who)
    log.seen("abcdefgh12345678", who)
    items = [log.queue.get_nowait() for _ in range(log.queue.qsize())]
    assert [(row is not None, visit is not None) for row, visit in items] == [(True, True), (True, False)]
    assert items[0][0][5] == "129.105.12.34"


def test_pages_ask_for_client_hints(monkeypatch):
    from fastapi.testclient import TestClient

    import app

    monkeypatch.setenv("FEEDBACK_KEY", "pw")
    client = TestClient(app.app, base_url="https://prowl.nu")
    page = client.get("/analytics", auth=("me", "pw"))
    assert page.status_code == 200 and page.headers["accept-ch"] == visitors.ACCEPT_CH
    assert "accept-ch" not in client.get("/api/nothing").headers
