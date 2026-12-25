"""Analytics: how the site is used, counted from the query log and the feedback.

The site shows this at /analytics (analytics.html, served by app) to whoever
gives the password in FEEDBACK_KEY. Nothing is stored for it: summary takes
the events of the visits to count from the query log (see querylog) and the
responses those visits gave (see feedback), and summarize counts them.

The page asks again every few seconds, so what the counts need of a visit (its
digest) is kept in memory between requests, and only the visits whose mark
(see MARKS) has changed are read again, READ at a time. The marks are asked for
at every request, and every change to the log changes them: an event stored
late or out of order, a visit's row that arrives or is filled in, and rows
deleted or changed by hand. Feedback is read whole every
time. What is kept is let go KEEP seconds after the last request.

What is counted, and the numbers that decide it:

- A visit is one tab's stay, as in the query log. Only a visit that did
  something is counted: typed a search, clicked a name, completed one in
  the search box, took an example query, changed a filter, turned a page,
  clicked, opened an abstract, shared, or was shown the feedback question.
  Nearly every visit that only opened a page is a crawler's, whatever its
  User-Agent says, and one that is a person's cannot be told from those. A
  visit any of whose events is a bot's is left out, as is one Cloudflare
  knows for a crawler (see visitors), and so is the site's own testing
  unless it is asked for.
- Results update as a visitor types, so most searches are of a query half
  typed. A visit's searches that were on screen (see querylog) are taken in
  order, those in a row with the same query, lowercased and its spaces
  collapsed, as one: a change of filter or page is not another search. Such a
  search was settled on when the next came more than PAUSE seconds after it,
  when the visitor clicked, opened or shared one of its results, or when it
  was the visit's last. Only those are counted as searches, and an empty
  query, which browses, never is.
- A search led to a click when the visitor followed a link of one of its
  results, the title's or a source's. It found nothing when its results, as
  last filtered, were none. From 2026-12-18 a query's results are only the
  projects likely to be relevant to it (see search.Index.relevance), where
  before they were nearly every project, so from then on far more searches
  find nothing.
- The lists count the visits that made a search, not the times it was made.
  A search nobody clicked on is one made in UNCLICKED or more visits that had
  results and led to no click in any.
- The feedback question was answered when a response came from the visit
  after it was shown, closed when the visitor dismissed it without one, and
  left alone otherwise.
- Who a visit is comes from its row of the visits table (see visitors):
  where its address is, whether it is Northwestern's, whose network it is,
  the browser's time zone, the browser and device, and the site that linked
  to it. Visits begun before the table have none. The lists of places,
  networks, browsers and referrers count visits, as the other lists do.
- Every visit counted is replayed, newest first, PAGE to a page: its
  settled searches, what it browsed with an empty query (each change of
  filters once), the project pages it opened, what it did with results, and
  the feedback question and its answers, at most STORY of them.
- Days are those of ZONE, the university's.
"""

import hashlib
import os
import random
import statistics
import threading
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo

import feedback
import querylog
import visitors
from pipeline.disciplines import DISCIPLINES

PAUSE = 2.0  # seconds; the gaps between a visit's typed searches thin out by 1.5
LIST = 20  # the rows of each list
UNCLICKED = 3
PAGE = 50  # the visits replayed on one page
STORY = 40  # the most that is told of one of them
RANGES = {"day": 1, "week": 7, "month": 30, "all": None}  # days back
ZONE = ZoneInfo("America/Chicago")
NAMES = {id: name for id, name, _ in DISCIPLINES}
READ = 200  # the visits whose events are in memory at once
KEEP = 600  # seconds
BANDS = (("Result 1", 1, 1), ("Results 2 to 3", 2, 3), ("Results 4 to 10", 4, 10), ("Beyond 10", 11, None))

# What marks a visit as one that did something: any search except those the
# page opened on and those whose cause is unknown. The index holds only these events,
# a few among the millions of page loads, so finding the visits to count does
# not read the whole log. Its name carries a hash of ACTED, as Postgres uses a
# partial index only for queries that imply its predicate: a changed ACTED gets
# a new index, and prepare drops the old ones.
ACTED = "(kind IN ('click', 'expand', 'share', 'ask', 'dismiss') OR (kind = 'search' AND data->>'cause' <> 'load'))"
ACTED_INDEX = f"events_acted_{hashlib.sha1(ACTED.encode()).hexdigest()[:8]}"
INDEX = f"CREATE INDEX IF NOT EXISTS {ACTED_INDEX} ON events (at) WHERE {ACTED}"
# The visits that did something since a time (ever, for null), each with its
# mark: how many events it has, when its latest was, which version of its row
# the visits table holds (Postgres's own xmin, new each time a row is written),
# and how many events were ever changed in place, which only a hand does and
# Postgres counts up to ten seconds or so late.
MARKS = f"""
SELECT acted.visit, mine.n, mine.last,
    (SELECT xmin::text FROM visits WHERE visits.visit = acted.visit) AS version,
    (SELECT pg_stat_get_tuples_updated('events'::regclass)) AS changed
FROM (SELECT DISTINCT visit FROM events WHERE {ACTED} AND visit IS NOT NULL AND (%s::timestamptz IS NULL OR at >= %s)) AS acted
CROSS JOIN LATERAL (SELECT count(*) AS n, max(at) AS last FROM events WHERE events.visit = acted.visit) AS mine
"""
# What a search or a project's page logs that nothing here reads, most of it by size.
UNREAD = ["results", "similar", "sha", "n", "offset", "weaker", "all", "sort", "verbatim", "record", "number"]
made = False  # whether the tables and the index are known to exist
kept: dict[str, tuple[list, "Visit | None"]] = {}  # each visit's mark and digest
letting_go: threading.Timer | None = None


class Visit(NamedTuple):
    """What the counts need of a visit: its digest."""

    id: str
    begun: tuple[datetime, int]  # its first event's time and id, the order visits are counted in
    last: datetime
    device: str | None
    internal: bool
    searches: list[tuple[str, str, int | None, bool]]  # those settled on: key, q, total and whether one of the results was clicked
    ms: list[float]  # how long each search took, settled on or not
    clicks: list[tuple]  # project, on, rank, link
    ask: tuple[datetime, str | None] | None  # when the feedback question was first shown, and why
    dismissed: bool
    who: tuple | None  # campus, place, network, browser and referrer, as the lists name them


def prepare(conn) -> None:
    """Make the tables and the index where they are missing, and drop the
    indexes of an ACTED before this one. The connection commits each statement,
    so that no lock on the log outlasts it."""
    global made
    from psycopg import sql

    conn.execute(querylog.SCHEMA)
    conn.execute(feedback.SCHEMA)
    conn.execute(INDEX)
    stale = conn.execute(
        "SELECT indexname FROM pg_indexes WHERE tablename = 'events' AND indexname LIKE 'events\\_acted%%' AND indexname <> %s",
        (ACTED_INDEX,),
    ).fetchall()
    for row in stale:
        conn.execute(sql.SQL("DROP INDEX IF EXISTS {}").format(sql.Identifier(row["indexname"])))
    made = True


def read(conn, ids: list[str]) -> dict[str, tuple[list[dict], dict | None]]:
    """Each of these visits' events, oldest first, without what is UNREAD, and
    its row of the visits table, None for one that has none."""
    events = defaultdict(list)
    for e in conn.execute("SELECT id, at, visit, kind, internal, data - %s::text[] AS data FROM events WHERE visit = ANY(%s) ORDER BY at, id", (UNREAD, ids)):
        events[e["visit"]].append(e)
    who = {r["visit"]: r for r in conn.execute("SELECT * FROM visits WHERE visit = ANY(%s)", (ids,))}
    return {id: (mine, who.get(id)) for id, mine in events.items()}


def digests(conn, since: datetime | None) -> list[Visit]:
    """The digests of the visits that did something since then, but a bot's,
    in the order they began, reading only those not kept as they now are.
    Requests made at once each read in an order of their own, and skip what
    another has read meanwhile, so that they share a long read."""
    marks = {id: mark for id, *mark in (m.values() for m in conn.execute(MARKS, (since, since)))}
    found: dict[str, Visit | None] = {}

    def missing(ids: list[str]) -> list[str]:
        """Those of these visits not kept as they now are, once the rest are found."""
        held = {id: kept.get(id) for id in ids}
        found.update({id: h[1] for id, h in held.items() if h and h[0] == marks[id]})
        return [id for id in ids if id not in found]

    left = missing(list(marks))
    random.shuffle(left)
    for i in range(0, len(left), READ):
        for id, (events, row) in read(conn, missing(left[i : i + READ])).items():
            found[id] = digest(events, row)
            kept[id] = marks[id], found[id]
    return sorted((v for v in found.values() if v), key=lambda v: v.begun)


def let_go_later() -> None:
    """Let go of what is kept once KEEP seconds pass without another call."""
    global letting_go
    if letting_go:
        letting_go.cancel()
    letting_go = threading.Timer(KEEP, kept.clear)
    letting_go.daemon = True
    letting_go.start()


def same(q) -> str:
    """A query as the lists group it."""
    return " ".join(q.lower().split()) if isinstance(q, str) else ""


def seen(events: list[dict]) -> list[dict]:
    """The searches of one visit, from its events in order, whose results
    were on screen (see querylog), and its last search."""
    searches = [e for e in events if e["kind"] == "search"]
    on_screen = {e["data"].get("shown") for e in searches} | {e["data"].get("seq") for e in events if e["kind"] != "search"}
    return [e for i, e in enumerate(searches) if e["data"].get("seq") is None or e["data"]["seq"] in on_screen or i == len(searches) - 1]


def filters(e: dict) -> tuple:
    """A search's filters: its sources, disciplines and years."""
    source = e["data"].get("source")
    sources = tuple(source) if isinstance(source, list) else (source,) if source else ()
    return sources, tuple(e["data"].get("discipline") or ()), e["data"].get("from"), e["data"].get("to")


def browsed(events: list[dict]) -> list[dict]:
    """What one visit browsed with an empty query, from its events in order:
    its searches seen without a query, told once for each change of filters."""
    out, last = [], None
    for e in seen(events):
        if same(e["data"].get("q")):
            last = None
            continue
        if filters(e) != last:
            last = filters(e)
            sources, disciplines, start, end = last
            out.append({"at": e["at"], "kind": "browse", "sources": list(sources), "disciplines": [NAMES.get(d, d) for d in disciplines], "from": start, "to": end, "total": e["data"].get("total")})
    return out


def settled(events: list[dict]) -> list[dict]:
    """The searches one visit settled on, in order, from its events in
    order: each {q, key, total, at, clicks}, clicks being the ranks of the
    results whose links the visitor followed (None for one not reported)."""
    runs: list[list[dict]] = []
    for e in seen(events):
        if runs and same(runs[-1][-1]["data"].get("q")) == same(e["data"].get("q")):
            runs[-1].append(e)
        else:
            runs.append([e])
    used = defaultdict(list)  # a search's seq: what the visitor did with its results
    for e in events:
        if e["kind"] in querylog.KINDS and e["data"].get("on") == "search":
            used[e["data"].get("seq")].append(e)
    out = []
    for i, run in enumerate(runs):
        key = same(run[-1]["data"].get("q"))
        if not key:
            continue
        acts = [a for e in run if e["data"].get("seq") is not None for a in used[e["data"]["seq"]]]
        last = i == len(runs) - 1
        if last or acts or (runs[i + 1][0]["at"] - run[-1]["at"]).total_seconds() > PAUSE:
            out.append(
                {
                    "q": " ".join(run[-1]["data"]["q"].split()),
                    "key": key,
                    "total": run[-1]["data"].get("total"),
                    "at": run[0]["at"],
                    "clicks": [a["data"].get("rank") for a in acts if a["kind"] == "click"],
                }
            )
    return out


def unversioned(name: str) -> str:
    """A browser or system without its version: "iOS 18.2" as "iOS"."""
    family, _, last = name.rpartition(" ")
    return family if family and last[:1].isdigit() else name


def share(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def digest(events: list[dict], row: dict | None) -> Visit | None:
    """One visit's digest, from its events in order and its row of the visits
    table; None for a bot's."""
    if any(e["data"].get("device") == "bot" for e in events) or (row or {}).get("bot"):
        return None
    ask = next((e for e in events if e["kind"] == "ask"), None)
    w = visitors.describe(row)
    return Visit(
        id=events[0]["visit"],
        begun=(events[0]["at"], events[0]["id"]),
        last=events[-1]["at"],
        device=events[0]["data"].get("device"),
        internal=any(e["internal"] for e in events),
        searches=[(s["key"], s["q"], s["total"], bool(s["clicks"])) for s in settled(events)],
        ms=[e["data"]["ms"] for e in events if e["kind"] == "search" and isinstance(e["data"].get("ms"), (int, float))],
        clicks=[tuple(e["data"].get(k) for k in ("project", "on", "rank", "link")) for e in events if e["kind"] == "click"],
        ask=(ask["at"], ask["data"].get("cause")) if ask else None,
        dismissed=any(e["kind"] == "dismiss" for e in events),
        who=w
        and (
            w["campus"],
            w["place"],
            w["network"] or (w["asn"] and f"AS{w['asn']}"),
            w["browser"] and " on ".join(unversioned(x) for x in (w["browser"], w["os"]) if x),
            w["referrer"],
        ),
    )


def summarize(visits: list[Visit], responses: list[dict], since: datetime | None, now: datetime, internal: bool, named, page: int, events_of) -> dict:
    """What the page shows, from the digests of the visits that did something,
    in the order they began, and every response that names a visit, oldest
    first, with the page-th PAGE of visits replayed. named gives a project's
    {title, number} from the id an event names it by, or None, and events_of
    what read returns for the visits replayed."""
    answers = defaultdict(list)
    for r in responses:
        answers[r["visit"]].append(r)
    visits = [v for v in visits if (internal or not v.internal) and (since is None or v.last >= since)]

    searches = [s for v in visits for s in v.searches]
    took = [ms for v in visits for ms in v.ms]

    hourly = since is not None and now - since <= timedelta(days=1)
    step = timedelta(hours=1) if hourly else timedelta(days=1)

    def bucket(at: datetime) -> datetime:
        """The start of at's hour or day on ZONE's clocks, as they read."""
        local = at.astimezone(ZONE).replace(tzinfo=None, minute=0, second=0, microsecond=0)
        return local if hourly else local.replace(hour=0)

    per = Counter(bucket(v.begun[0]) for v in visits)
    at = bucket(since if since is not None else min((v.begun[0] for v in visits), default=now))
    over = []
    while at <= bucket(now):
        over.append({"at": at.isoformat(), "visits": per.get(at, 0)})
        at += step

    queries = defaultdict(lambda: {"visits": set(), "searches": 0, "clicked": 0, "nothing": set(), "found": False, "said": Counter()})
    for v in visits:
        for key, said, total, clicked in v.searches:
            q = queries[key]
            q["visits"].add(v.id)
            q["searches"] += 1
            q["clicked"] += clicked
            q["said"][said] += 1
            if total == 0:
                q["nothing"].add(v.id)
            else:
                q["found"] = True

    def row(q: dict, **more) -> dict:
        return {"q": q["said"].most_common(1)[0][0], "visits": len(q["visits"]), "searches": q["searches"], "clicked": q["clicked"]} | more

    ranked = sorted(queries.values(), key=lambda q: (-len(q["visits"]), -q["searches"], q["said"].most_common(1)[0][0]))
    nothing = sorted((q for q in queries.values() if q["nothing"]), key=lambda q: (-len(q["nothing"]), q["said"].most_common(1)[0][0]))

    clicks = [c for v in visits for c in v.clicks]
    opened = defaultdict(set)
    for v in visits:
        for id, _, _, _ in v.clicks:
            project = named(id)
            if project:
                opened[(project["number"], project["title"])].add(v.id)
    ranks = [rank for _, on, rank, _ in clicks if on == "search" and isinstance(rank, int)]
    left = Counter(link for _, _, _, link in clicks if link not in (None, "page"))

    asked = []
    for v in visits:
        if v.ask is None:
            continue
        shown, cause = v.ask
        answer = next((r for r in answers[v.id] if r["created"] >= shown), None)
        asked.append({"cause": cause, "outcome": "answered" if answer else "closed" if v.dismissed else "alone", "found": answer and answer["found"]})

    def outcomes(of: list[dict]) -> dict:
        count = Counter(a["outcome"] for a in of)
        return {"shown": len(of), "answered": count["answered"], "closed": count["closed"], "alone": count["alone"]}

    def story(id: str, events: list[dict]) -> list[dict]:
        told = [{"at": s["at"], "kind": "search", "q": s["q"], "total": s["total"]} for s in settled(events)] + browsed(events)
        for e in events:
            if e["kind"] == "project":
                told.append({"at": e["at"], "kind": "project", "project": named(e["data"].get("project"))})
            elif e["kind"] in querylog.KINDS:
                told.append({"at": e["at"], "kind": e["kind"], "project": named(e["data"].get("project")), "rank": e["data"].get("rank") if e["data"].get("on") == "search" else None, "link": e["data"].get("link")})
            elif e["kind"] in querylog.ASKS:
                told.append({"at": e["at"], "kind": e["kind"]})
        told += [{"at": r["created"], "kind": "answer", "found": r["found"], "response": r["id"]} for r in answers[id]]
        told.sort(key=lambda t: t["at"])
        # A page opened by clicking a result is told by the click.
        told = [t for i, t in enumerate(told) if not (t["kind"] == "project" and i and told[i - 1]["kind"] == "click" and told[i - 1]["link"] == "page" and told[i - 1]["project"] == t["project"])]
        return [t | {"at": t["at"].isoformat()} for t in told[:STORY]]

    def replay(id: str, events: list[dict], row: dict | None) -> dict:
        return {
            "at": events[-1]["at"].isoformat(),
            "started": events[0]["at"].isoformat(),
            "device": events[0]["data"].get("device"),
            "internal": any(e["internal"] for e in events),
            "who": visitors.describe(row),
            "story": story(id, events),
        }

    described = [v.who for v in visits if v.who]

    def most(values) -> list[dict]:
        return [{"name": name, "visits": n} for name, n in Counter(x for x in values if x).most_common(LIST)]

    campus = Counter(on_campus for on_campus, *_ in described)
    where = {
        "described": len(described),
        "campus": {"on": campus[True], "off": campus[False]},
        "places": most(place for _, place, _, _, _ in described),
        "networks": most(network for _, _, network, _, _ in described),
        "browsers": most(browser for _, _, _, browser, _ in described),
        "referrers": most(referrer for *_, referrer in described),
        "unreferred": sum(1 for *_, referrer in described if not referrer),
    }

    replayed = sorted(visits, key=lambda v: v.last, reverse=True)
    pages = max(1, -(-len(replayed) // PAGE))
    page = min(max(page, 1), pages)
    recent = [v.id for v in replayed[(page - 1) * PAGE : page * PAGE]]
    events = events_of(recent)
    return {
        "visits": len(visits),
        "searches": len(searches),
        "clicked": share(sum(clicked for _, _, _, clicked in searches), len(searches)),
        "nothing": share(sum(total == 0 for _, _, total, _ in searches), len(searches)),
        "ms": round(statistics.median(took)) if took else None,
        "hourly": hourly,
        "over": over,
        "devices": dict(Counter(v.device or "unknown" for v in visits)),
        "queries": [row(q) for q in ranked[:LIST]],
        "found_nothing": [row(q, visits=len(q["nothing"])) for q in nothing[:LIST]],
        "unclicked": [row(q) for q in ranked if len(q["visits"]) >= UNCLICKED and q["found"] and not q["clicked"]][:LIST],
        "opened": [{"number": n, "title": t, "visits": len(who)} for (n, t), who in sorted(opened.items(), key=lambda o: (-len(o[1]), o[0][1]))[:LIST]],
        "ranks": [{"band": name, "clicks": sum(1 for r in ranks if r >= low and (high is None or r <= high))} for name, low, high in BANDS],
        "left": [{"source": source, "clicks": n} for source, n in left.most_common()],
        "ask": outcomes(asked)
        | {
            "causes": {cause: outcomes([a for a in asked if a["cause"] == cause]) for cause in querylog.ASK_CAUSES},
            "found": dict(Counter(a["found"] or "unsaid" for a in asked if a["outcome"] == "answered")),
        },
        "where": where,
        "recent": [replay(id, *events[id]) for id in recent if id in events],
        "page": page,
        "pages": pages,
        "unclicked_visits": UNCLICKED,
    }


def summary(span: str, internal: bool, named, page: int = 1) -> dict | None:
    """The page's numbers for one of RANGES, with the page-th PAGE of visits
    replayed; None when the log could not be read."""
    now = datetime.now(UTC)
    days = RANGES[span]
    since = now - timedelta(days=days) if days is not None else None
    url = os.environ.get("DATABASE_URL")
    if not url:
        return None
    import psycopg
    from psycopg.rows import dict_row

    try:
        # Postgres would spend longer compiling MARKS than running it.
        with psycopg.connect(url, connect_timeout=5, autocommit=True, options="-c jit=off", row_factory=dict_row) as conn:
            if not made:
                prepare(conn)
            visits = digests(conn, since)
            responses = conn.execute("SELECT id, visit, created, found FROM feedback WHERE visit IS NOT NULL ORDER BY created, id").fetchall()
            return summarize(visits, responses, since, now, internal, named, page, lambda ids: read(conn, ids))
    except (psycopg.Error, OSError) as e:
        print(f"analytics: {type(e).__name__}, the log was not read", flush=True)
        return None
    finally:
        let_go_later()
