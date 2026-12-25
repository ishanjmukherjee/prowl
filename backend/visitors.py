"""Who a visit is: where it connects from, and on what.

The query log (see querylog) keeps the address of every event it writes,
and once a visit, in the visits table, what its requests say of it.
request() reads that from a request's headers, and describe() turns a row of
the table into what the analytics page shows.

What a request says of its visitor:

- Its address. prowl.nu is served through Cloudflare, so the app sees
  Cloudflare's address as the client's; Cloudflare passes the visitor's in
  CF-Connecting-IP. A Transform Rule on the prowl.nu zone ("Prowl visitor
  details", under Rules, Transform Rules, Request Header Transform) sets
  these on every request for prowl.nu and www.prowl.nu, replacing any of the
  same names the visitor sent:
  - X-Edge-Key: the web service's EDGE_KEY variable, a secret that says the
    request came through Cloudflare. A request sent to Railway's address
    directly could carry any header, so CF-Connecting-IP and the X-Edge-*
    headers are believed only beside the key. Without it the address is
    Railway's X-Real-IP, else the first of X-Forwarded-For, else the
    connection's, and edge is false.
  - X-Edge-City, -Region, -Region-Code, -Country (ISO code), -Continent,
    -Postal, -Lat, -Lon and -Timezone: where Cloudflare places the address
    (its ip.src.* fields). This is a reading of the address, not of the
    visitor: a phone on a cellular network is often placed at its carrier's
    hub, and a VPN wherever it ends.
  - X-Edge-Asn: the number of the network the address belongs to.
  - X-Edge-Bot: whether Cloudflare knows the client for a crawler or other
    well-behaved bot (its cf.client.bot), "true" or "false". Crawlers that
    run the page's scripts, as Google's does, get a visit id as a person's
    browser does; the analytics page leaves out the visits this marks.
- Its User-Agent, kept whole.
- Its Client Hints, which Chrome, Edge and the browsers built on Chromium
  send in place of what their User-Agent no longer says: it gives every Mac
  as "Mac OS X 10.15", every Windows as "Windows NT 10.0" and an Android
  phone as "K". The app asks for them in an Accept-CH header (ACCEPT_CH),
  and the browser sends them with the requests the page makes after it.
  Safari and Firefox send none. Sec-CH-UA-Platform and -Platform-Version
  give the system and its real version, Sec-CH-UA-Model a phone's model, and
  Sec-CH-UA-Full-Version-List (or Sec-CH-UA, sent unasked) the browser's
  brands, which name a Brave or a Chromium that its User-Agent calls Chrome.
- X-Client, which the frontend sends with every request and puts in its
  reports as client (clientInfo in frontend/src/telemetry.ts), as a query
  string: tz, the browser's time zone, which is the visitor's own, unlike the
  address's; lang, its first language; screen, the screen's size in CSS
  pixels and its pixel ratio ("390x844@3"); view, the window's size; ref,
  the host of the page that linked to the site, if another site's.

What is worked out when the table is read, so that a better parser or list
mends past visits too:

- The browser, its operating system and the device, from the User-Agent
  (the ua-parser package).
- Whether the visitor was on Northwestern's network: its address in one of
  NORTHWESTERN's blocks, or its network one of NORTHWESTERN_ASNS (which
  covers its IPv6 addresses too), as ARIN registers them to Northwestern
  University (organization NORTHW-9-Z, read 2026-12-18).
- Whose network it is, from DB-IP's table of networks (data/asn_names.tsv.gz,
  see pipeline.fetch_dbip).
- Whether its browser and its network look like a crawler's (signals), for
  crawlers that call themselves a person's browser.
"""

import gzip
import ipaddress
import re
import urllib.parse
from functools import cache
from pathlib import Path

from ua_parser import parse

NAMES = Path(__file__).resolve().parents[1] / "data" / "asn_names.tsv.gz"
NORTHWESTERN = [
    ipaddress.ip_network(n)
    for n in (
        "129.105.0.0/16",
        "165.124.0.0/16",
        "192.26.85.0/24",
        "192.26.86.0/24",
        "192.26.87.0/24",
        "192.31.155.0/24",
        "192.31.253.0/24",
        "192.5.143.0/24",
        "199.249.165.0/24",
        "199.249.166.0/23",
        "199.249.168.0/23",
        "199.74.64.0/18",
        "8.28.178.0/23",
    )
]
NORTHWESTERN_ASNS = {103, 5099, 7326}
# Networks that rent servers, or carry the traffic of those that do, where
# few people browse from but those on a VPN. First, the ones the crawler of
# CRAWLER_WINDOW came through in December 2026; then large clouds. Cloudflare,
# Akamai and Fastly are left out on purpose: iCloud Private Relay sends
# Safari's visitors through them.
HOSTING_ASNS = {
    2914, 3257, 9009, 18779, 27411, 30058, 46635, 47007, 55470, 62874, 64249, 201341, 203061, 212238, 263740, 394474, 396356,
    8075, 14061, 14618, 16276, 16509, 20473, 24940, 31898, 45090, 45102, 51167, 55990, 60781, 63949, 132203, 136907, 207990, 396982,
}  # fmt: skip
# The screen and window of a crawler that calls itself Chrome on Linux and
# made nearly every visit of December 2026: its window is a pixel narrower
# than its screen. Its Chrome's version is not looked at, as it goes up.
CRAWLER_WINDOW = ("1920x1080@1", "1919x992")

# The columns of the visits table that a request fills, in order.
FIELDS = (
    "ip", "edge", "user_agent", "city", "region", "region_code", "country", "continent", "postal", "latitude", "longitude",
    "cf_timezone", "asn", "timezone", "language", "screen", "view", "referrer", "bot", "platform", "platform_version",
    "model", "brands",
)  # fmt: skip
# The Client Hints the app asks browsers for, beyond those they send unasked.
ACCEPT_CH = "Sec-CH-UA-Platform-Version, Sec-CH-UA-Model, Sec-CH-UA-Full-Version-List"
HINTS = {"platform": "sec-ch-ua-platform", "platform_version": "sec-ch-ua-platform-version", "model": "sec-ch-ua-model"}
LONGEST_BRANDS = 300  # characters of a list of brands, which run to about 120
EDGE = {
    "city": "x-edge-city",
    "region": "x-edge-region",
    "region_code": "x-edge-region-code",
    "country": "x-edge-country",
    "continent": "x-edge-continent",
    "postal": "x-edge-postal",
    "cf_timezone": "x-edge-timezone",
}
# What the browser's own fields may be.
CLIENT = {
    "timezone": ("tz", re.compile(r"[A-Za-z][A-Za-z0-9_+-]*(/[A-Za-z0-9_+-]+){0,2}")),
    "language": ("lang", re.compile(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{1,8}){0,4}")),
    "screen": ("screen", re.compile(r"\d{2,5}x\d{2,5}@\d{1,2}(\.\d{1,3})?")),
    "view": ("view", re.compile(r"\d{1,5}x\d{1,5}")),
    "referrer": ("ref", re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*")),
}
MOBILE = re.compile(r"Mobi|Android|iPhone|iPad")  # in the User-Agent of a phone or tablet
LONGEST = 100  # characters of any one field
LONGEST_AGENT = 1000  # characters of a User-Agent, which run to about 300


def address(value: str | None) -> str | None:
    """An IP address as written in a header, or None for anything else."""
    try:
        return str(ipaddress.ip_address(value.strip())) if value else None
    except ValueError:
        return None


def text(value: str | None, longest: int = LONGEST) -> str | None:
    """A header's value as text, at most longest characters. Headers arrive
    as bytes read one to a character, so a city such as São Paulo, sent in
    UTF-8, is decoded again."""
    if not value:
        return None
    try:
        value = value.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    value = " ".join(value.split())
    return value[:longest] or None


def number(value: str | None, kind=float, low=-180, high=180):
    try:
        n = kind(value)
    except (TypeError, ValueError):
        return None
    return n if low <= n <= high else None


def hint(value: str | None, longest: int = LONGEST) -> str | None:
    """A Client Hint's value, which is written as a quoted string."""
    value = text(value, longest)
    if value and len(value) >= 2 and value[0] == value[-1] == '"':
        value = value[1:-1].strip()
    return value or None


def client(value) -> dict:
    """The browser's own fields from an X-Client header or a report's client,
    each kept only if it looks as it should."""
    out = dict.fromkeys(CLIENT)
    if not isinstance(value, str) or len(value) > 1000:
        return out
    sent = urllib.parse.parse_qs(value, max_num_fields=20)
    for field, (name, pattern) in CLIENT.items():
        got = (sent.get(name) or [""])[0].strip()
        if field == "referrer":
            got = got.lower()
        if got and len(got) <= LONGEST and pattern.fullmatch(got):
            out[field] = got
    return out


def request(headers, peer: str | None, key: str | None, sent=None) -> dict:
    """What a request says of its visitor, as the visits table's FIELDS.
    headers are the request's, peer the address it connected from, key
    EDGE_KEY, and sent the client field of a report's body, where a report
    carries the browser's fields (sendBeacon sends no headers of its own)."""
    edge = bool(key) and headers.get("x-edge-key") == key
    if edge:
        ip = address(headers.get("cf-connecting-ip"))
    else:
        forwarded = (headers.get("x-forwarded-for") or "").split(",")[0]
        ip = address(headers.get("x-real-ip")) or address(forwarded) or address(peer)
    out = dict.fromkeys(FIELDS) | {"ip": ip, "edge": edge, "user_agent": text(headers.get("user-agent"), LONGEST_AGENT)}
    if edge:
        out |= {field: text(headers.get(name)) for field, name in EDGE.items()}
        out["latitude"] = number(headers.get("x-edge-lat"), low=-90, high=90)
        out["longitude"] = number(headers.get("x-edge-lon"))
        out["asn"] = number(headers.get("x-edge-asn"), int, 1, 2**32 - 1)
        out["bot"] = {"true": True, "false": False}.get((headers.get("x-edge-bot") or "").strip().lower())
    out |= {field: hint(headers.get(name)) for field, name in HINTS.items()}
    out["brands"] = text(headers.get("sec-ch-ua-full-version-list") or headers.get("sec-ch-ua"), LONGEST_BRANDS)
    return out | client(sent if sent is not None else headers.get("x-client"))


@cache
def networks() -> dict[int, str]:
    """Each network's owner's name, by its number; empty without the table."""
    try:
        with gzip.open(NAMES, "rt", encoding="utf-8") as fh:
            return {int(n): name for n, name in (line.rstrip("\n").split("\t", 1) for line in fh)}
    except OSError:
        return {}


def on_campus(ip, asn: int | None) -> bool | None:
    """Whether an address is Northwestern's; None when there is no address."""
    if asn in NORTHWESTERN_ASNS:
        return True
    if not ip:
        return None
    ip = ipaddress.ip_address(str(ip))
    return any(ip in n for n in NORTHWESTERN)


def signals(row: dict | None) -> list[str]:
    """What in a visit's row of the visits table looks like a crawler's:

    - "browser": Chrome on Linux in CRAWLER_WINDOW, or a computer's browser
      whose page is as large as the whole screen. A person's window loses
      some of the screen to the browser's own bars, unless it is full screen;
      crawlers that name themselves mostly report the two the same.
    - "network": one of HOSTING_ASNS.

    Neither says enough: a person may be on a VPN or browse full screen, and
    a person's agent may do both (see analytics.automated, which looks at
    what the visit did too)."""
    if not row:
        return []
    out = []
    agent, screen, view = row.get("user_agent") or "", row.get("screen"), row.get("view")
    crawler = "X11; Linux" in agent and "Chrome/" in agent and (screen, view) == CRAWLER_WINDOW
    whole = bool(agent and screen and view) and not MOBILE.search(agent) and screen.split("@")[0] == view
    if crawler or whole:
        out.append("browser")
    if row.get("asn") in HOSTING_ASNS:
        out.append("network")
    return out


def version(*parts) -> str:
    return ".".join(p for p in parts if p)


@cache
def software(user_agent: str | None) -> tuple[str | None, str | None, str | None]:
    """The browser, operating system and device a User-Agent names, as
    "Mobile Safari 18", "iOS 18.2" and "iPhone"; None for one it does not."""
    if not user_agent:
        return None, None, None
    got = parse(user_agent)
    agent = got.user_agent and got.user_agent.family != "Other" and f"{got.user_agent.family} {got.user_agent.major or ''}".strip()
    family = got.os and ("macOS" if got.os.family == "Mac OS X" else got.os.family)
    system = family and family != "Other" and f"{family} {version(got.os.major, got.os.minor)}".strip()
    device = got.device and got.device.family not in ("Other", "Spider") and got.device.family
    return agent or None, system or None, device or None


BRAND = re.compile(r'"([^"]+)"\s*;\s*v\s*=\s*"([^"]+)"')
SYSTEMS = {"macOS": "macOS", "Android": "Android", "Chrome OS": "ChromeOS", "Chromium OS": "ChromeOS"}


def brand(brands: str | None) -> str | None:
    """The browser a list of Client Hint brands names, with its major
    version ("Brave 131"), leaving out Chromium, which every one of them is
    built on, and the made-up brands Chrome adds so that no site relies on
    the list's order ("Not_A Brand"); "Chromium 131" when that is all."""
    named = [(b, v.split(".")[0]) for b, v in BRAND.findall(brands or "") if not re.search(r"not.a.brand", b, re.IGNORECASE)]
    for b, v in named:
        if b != "Chromium":
            return f"{b} {v}"
    return f"Chromium {named[0][1]}" if named else None


def hinted(platform: str | None, platform_version: str | None) -> str | None:
    """The operating system Client Hints name, with its version: "macOS
    15.2", "Windows 11", "Android 14"; None where they do not say more than
    the User-Agent. Windows reports 13 and up for Windows 11 and 1 to 10 for
    10, as Microsoft documents."""
    parts = [int(p) if p.isdecimal() else None for p in (platform_version or "").split(".")]
    if not platform or not parts or parts[0] is None:
        return None
    if platform == "Windows":
        return "Windows 11" if parts[0] >= 13 else "Windows 10" if parts[0] >= 1 else None
    if platform in SYSTEMS:
        shown = [str(p) for p in parts[:2] if p is not None]
        if len(shown) == 2 and shown[1] == "0":
            shown = shown[:1]
        return f"{SYSTEMS[platform]} {'.'.join(shown)}"
    return None


def describe(row: dict | None) -> dict | None:
    """What the analytics page shows of a visit, from its row of the visits
    table; None for a visit that has none (every visit before the table)."""
    if not row:
        return None
    browser, system, device = software(row.get("user_agent"))
    # Where the User-Agent leaves them out, the Client Hints say which
    # Chromium browser, which system and which phone. A browser the
    # User-Agent already names (Edge, Opera, Samsung Internet) keeps its name.
    named = brand(row.get("brands"))
    if named and browser and browser.split(" ")[0] == "Chrome" and not named.startswith(("Google Chrome", "Microsoft Edge")):
        browser = named
    system = hinted(row.get("platform"), row.get("platform_version")) or system
    device = row.get("model") or device
    place = [row.get("city"), row.get("region") if row.get("region") != row.get("city") else None, row.get("country")]
    timezone = row.get("timezone") or row.get("cf_timezone")
    return {
        "ip": str(row["ip"]) if row.get("ip") else None,
        "edge": row.get("edge"),
        "place": ", ".join(p for p in place if p) or None,
        "city": row.get("city"),
        "region": row.get("region"),
        "country": row.get("country"),
        "latitude": row.get("latitude"),
        "longitude": row.get("longitude"),
        "timezone": timezone,
        "timezone_from": None if not timezone else "browser" if row.get("timezone") else "address",
        "campus": on_campus(row.get("ip"), row.get("asn")),
        "asn": row.get("asn"),
        "network": networks().get(row["asn"]) if row.get("asn") else None,
        "browser": browser,
        "os": system,
        "device": device,
        "language": row.get("language"),
        "screen": row.get("screen"),
        "view": row.get("view"),
        "referrer": row.get("referrer"),
        "bot": row.get("bot"),
    }
