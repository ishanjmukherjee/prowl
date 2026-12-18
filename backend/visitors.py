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
- Its User-Agent, kept whole.
- X-Client, which the frontend sends with every request and puts in its
  reports as client (clientInfo in frontend/src/App.tsx), as a query string:
  tz, the browser's time zone, which is the visitor's own, unlike the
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

# The columns of the visits table that a request fills, in order.
FIELDS = (
    "ip", "edge", "user_agent", "city", "region", "region_code", "country", "continent", "postal", "latitude", "longitude",
    "cf_timezone", "asn", "timezone", "language", "screen", "view", "referrer",
)  # fmt: skip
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
    system = got.os and got.os.family != "Other" and f"{got.os.family} {version(got.os.major, got.os.minor)}".strip()
    device = got.device and got.device.family not in ("Other", "Spider") and got.device.family
    return agent or None, system or None, device or None


def describe(row: dict | None) -> dict | None:
    """What the analytics page shows of a visit, from its row of the visits
    table; None for a visit that has none (every visit before the table)."""
    if not row:
        return None
    browser, system, device = software(row.get("user_agent"))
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
    }
