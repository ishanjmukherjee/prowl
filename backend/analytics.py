"""Analytics: how the site is used, counted from the query log and the feedback.

The site shows this at /analytics (analytics.html, served by app) to whoever
gives the password in FEEDBACK_KEY. Nothing is stored for it: read takes the
events of the visits to count from the query log (see querylog) and the
responses those visits gave (see feedback), and summarize counts them.

What is counted, and the numbers that decide it:

- A visit is one tab's stay, as in the query log. Only a visit that did
  something is counted: typed a search, clicked a name, completed one in
  the search box, took an example query, changed a filter, turned a page,
  clicked, opened an abstract, shared, or was shown the feedback question.
  Nearly every visit that only opened a page is a crawler's, whatever its
  User-Agent says, and one that is a person's cannot be told from those. A
  link to a page past the last of a search's results opens the last page
  instead, which the log has as a page turned (see corrected): the site did
  that, not the visitor, so it alone does not count a visit either.
- Bots' visits are set aside, and the page says how many, and why. One is a
  bot's when its User-Agent says so (as querylog.BOT reads it now, whatever
  it said when the visit was logged), when Cloudflare knows it for a crawler
  (see visitors), or when it looks automated: at least SIGNALS of a browser
  like a crawler's, a hosting company's network (both visitors.signals) and
  a visitor who did nothing but be shown the feedback question, which needs
  only a page left open. One alone is not enough, as people use VPNs. Visits
  without a row of the visits table can't be weighed, and are counted.
  Nothing is stored of this or deleted, so changing a rule changes how past
  visits are counted too.
- The site's own testing is left out unless it is asked for.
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
import statistics
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import feedback
import querylog
import visitors
from pipeline.disciplines import DISCIPLINES

PAUSE = 2.0  # seconds; the gaps between a visit's typed searches thin out by 1.5
LIST = 20  # the rows of each list
UNCLICKED = 3
SIGNALS = 2  # of the three signs of a bot, how many set a visit aside
PAGE = 50  # the visits replayed on one page
STORY = 40  # the most that is told of one of them
RANGES = {"day": 1, "week": 7, "month": 30, "all": None}  # days back
ZONE = ZoneInfo("America/Chicago")
NAMES = {id: name for id, name, _ in DISCIPLINES}
BANDS = (("Result 1", 1, 1), ("Results 2 to 3", 2, 3), ("Results 4 to 10", 4, 10), ("Beyond 10", 11, None))

# What marks a visit as one that did something: any search except those the
# page opened on and those whose cause is unknown. The index holds only these events,
# a few among the millions of page loads, so finding the visits to count does
# not read the whole log. Its name carries a hash of ACTED, as Postgres uses a
# partial index only for queries that imply its predicate: a changed ACTED gets
# a new index, and read drops the old ones.
ACTED = "(kind IN ('click', 'expand', 'share', 'ask', 'dismiss') OR (kind = 'search' AND data->>'cause' <> 'load'))"
ACTED_INDEX = f"events_acted_{hashlib.sha1(ACTED.encode()).hexdigest()[:8]}"
INDEX = f"CREATE INDEX IF NOT EXISTS {ACTED_INDEX} ON events (at) WHERE {ACTED}"
made = False  # whether the tables and the index are known to exist


def read(url: str | None, since: datetime | None) -> tuple[list[dict], list[dict], dict[str, dict]] | None:
    """The events of the visits that did something since then (ever, for
    None), oldest first, without the lists of results, every response that
    names a visit, and those visits' rows of the visits table, by visit;
    None when they could not be read."""
    global made
    if not url:
        return None
    import psycopg
    from psycopg import sql
    from psycopg.rows import dict_row

    try:
        with psycopg.connect(url, connect_timeout=5, row_factory=dict_row) as conn:
            if not made:
                conn.execute(querylog.SCHEMA)
                conn.execute(feedback.SCHEMA)
                conn.execute(INDEX)
                stale = conn.execute(
                    "SELECT indexname FROM pg_indexes WHERE tablename = 'events' AND indexname LIKE 'events\\_acted%%' AND indexname <> %s",
                    (ACTED_INDEX,),
                ).fetchall()
                for row in stale:
                    conn.execute(sql.SQL("DROP INDEX IF EXISTS {}").format(sql.Identifier(row["indexname"])))
            visits = conn.execute(
                f"SELECT DISTINCT visit FROM events WHERE {ACTED} AND visit IS NOT NULL AND (%s::timestamptz IS NULL OR at >= %s)",
                (since, since),
            ).fetchall()
            ids = [v["visit"] for v in visits]
            events = conn.execute(
                "SELECT at, visit, kind, internal, data - 'results' - 'similar' AS data FROM events WHERE visit = ANY(%s) ORDER BY at, id",
                (ids,),
            ).fetchall()
            responses = conn.execute("SELECT id, visit, created, found FROM feedback WHERE visit IS NOT NULL ORDER BY created, id").fetchall()
            who = {r["visit"]: r for r in conn.execute("SELECT * FROM visits WHERE visit = ANY(%s)", (ids,))}
        made = True
    except (psycopg.Error, OSError) as e:
        print(f"analytics: {type(e).__name__}, the log was not read", flush=True)
        return None
    return events, responses, who


def same(q) -> str:
    """A query as the lists group it."""
    return " ".join(q.lower().split()) if isinstance(q, str) else ""


def seen(events: list[dict]) -> list[dict]:
    """The searches of one visit, from its events in order, whose results
    were on screen (see querylog), and its last search."""
    searches = [e for e in events if e["kind"] == "search"]
    on_screen = {e["data"].get("shown") for e in searches} | {e["data"].get("seq") for e in events if e["kind"] != "search"}
    return [e for i, e in enumerate(searches) if e["data"].get("seq") is None or e["data"]["seq"] in on_screen or i == len(searches) - 1]


def corrected(events: list[dict]) -> list[dict]:
    """The page turns in one visit's events, in order, that the site made
    itself: the search before asked for a page past the last of its results,
    and the frontend went to the last (useSearch in
    frontend/src/search/useSearch.ts)."""
    out, last = [], None
    for e in events:
        if e["kind"] != "search":
            continue
        if e["data"].get("cause") == "page" and last:
            offset, total = last["data"].get("offset"), last["data"].get("total")
            if offset and total and offset >= total:
                out.append(e)
        last = e
    return out


def acts(events: list[dict]) -> list[dict]:
    """The events of one visit, in order, that say it did something, as
    ACTED finds them, without the page turns the site made itself."""
    moved = {id(e) for e in corrected(events)}
    return [
        e
        for e in events
        if e["kind"] in querylog.KINDS + querylog.ASKS or (e["kind"] == "search" and e["data"].get("cause") not in (None, "load") and id(e) not in moved)
    ]


def automated(events: list[dict], row: dict | None, answered: bool) -> list[str]:
    """The signs that one visit is a bot's, from its events in order, its row
    of the visits table and whether it gave feedback: "browser", "network"
    (see visitors.signals) and "idle", did nothing itself. Empty when they
    are fewer than SIGNALS."""
    signs = visitors.signals(row)
    if not answered and all(e["kind"] == "ask" for e in acts(events)):
        signs.append("idle")
    return signs if len(signs) >= SIGNALS else []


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


def summarize(
    events: list[dict], responses: list[dict], since: datetime | None, now: datetime, internal: bool, named, page: int = 1, who: dict[str, dict] | None = None
) -> dict:
    """What the page shows, from what read returns, with the page-th PAGE of
    visits replayed. named gives a project's {title, number} from the id an
    event names it by, or None."""
    who = who or {}
    by_visit = defaultdict(list)
    for e in events:
        by_visit[e["visit"]].append(e)
    answers = defaultdict(list)
    for r in responses:
        answers[r["visit"]].append(r)

    visits = []
    aside = Counter()  # visits left out, by why
    signs = Counter()  # those that look automated, by each sign of it
    for id, mine in by_visit.items():
        own = any(e["internal"] for e in mine)
        if (own and not internal) or (since is not None and mine[-1]["at"] < since):
            continue
        row = who.get(id) or {}
        device = querylog.device(row["user_agent"]) if row.get("user_agent") else mine[0]["data"].get("device")
        if device == "bot" or row.get("bot") or (not row.get("user_agent") and any(e["data"].get("device") == "bot" for e in mine)):
            aside["declared"] += 1
            continue
        if not own and (found := automated(mine, row, bool(answers[id]))):
            aside["automated"] += 1
            signs.update(found)
            continue
        if corrected(mine) and not acts(mine) and not answers[id]:
            aside["opened"] += 1
            continue
        visits.append({"id": id, "events": mine, "searches": settled(mine), "at": mine[0]["at"], "device": device, "who": visitors.describe(who.get(id))})

    searches = [s for v in visits for s in v["searches"]]
    took = [e["data"]["ms"] for v in visits for e in v["events"] if e["kind"] == "search" and isinstance(e["data"].get("ms"), (int, float))]

    hourly = since is not None and now - since <= timedelta(days=1)
    step = timedelta(hours=1) if hourly else timedelta(days=1)

    def bucket(at: datetime) -> datetime:
        """The start of at's hour or day on ZONE's clocks, as they read."""
        local = at.astimezone(ZONE).replace(tzinfo=None, minute=0, second=0, microsecond=0)
        return local if hourly else local.replace(hour=0)

    per = Counter(bucket(v["at"]) for v in visits)
    at = bucket(since if since is not None else min((v["at"] for v in visits), default=now))
    over = []
    while at <= bucket(now):
        over.append({"at": at.isoformat(), "visits": per.get(at, 0)})
        at += step

    queries = defaultdict(lambda: {"visits": set(), "searches": 0, "clicked": 0, "nothing": set(), "found": False, "said": Counter()})
    for v in visits:
        for s in v["searches"]:
            q = queries[s["key"]]
            q["visits"].add(v["id"])
            q["searches"] += 1
            q["clicked"] += bool(s["clicks"])
            q["said"][s["q"]] += 1
            if s["total"] == 0:
                q["nothing"].add(v["id"])
            else:
                q["found"] = True

    def row(q: dict, **more) -> dict:
        return {"q": q["said"].most_common(1)[0][0], "visits": len(q["visits"]), "searches": q["searches"], "clicked": q["clicked"]} | more

    ranked = sorted(queries.values(), key=lambda q: (-len(q["visits"]), -q["searches"], q["said"].most_common(1)[0][0]))
    nothing = sorted((q for q in queries.values() if q["nothing"]), key=lambda q: (-len(q["nothing"]), q["said"].most_common(1)[0][0]))

    clicks = [e for v in visits for e in v["events"] if e["kind"] == "click"]
    opened = defaultdict(set)
    for v in visits:
        for e in v["events"]:
            if e["kind"] == "click":
                project = named(e["data"].get("project"))
                if project:
                    opened[(project["number"], project["title"])].add(v["id"])
    ranks = [e["data"]["rank"] for e in clicks if e["data"].get("on") == "search" and isinstance(e["data"].get("rank"), int)]
    left = Counter(e["data"]["link"] for e in clicks if e["data"].get("link") not in (None, "page"))

    asked = []
    for v in visits:
        ask = next((e for e in v["events"] if e["kind"] == "ask"), None)
        if ask is None:
            continue
        answer = next((r for r in answers[v["id"]] if r["created"] >= ask["at"]), None)
        closed = any(e["kind"] == "dismiss" for e in v["events"])
        asked.append({"cause": ask["data"].get("cause"), "outcome": "answered" if answer else "closed" if closed else "alone", "found": answer and answer["found"]})

    def outcomes(of: list[dict]) -> dict:
        count = Counter(a["outcome"] for a in of)
        return {"shown": len(of), "answered": count["answered"], "closed": count["closed"], "alone": count["alone"]}

    def story(v: dict) -> list[dict]:
        told = [{"at": s["at"], "kind": "search", "q": s["q"], "total": s["total"]} for s in v["searches"]] + browsed(v["events"])
        for e in v["events"]:
            if e["kind"] == "project":
                told.append({"at": e["at"], "kind": "project", "project": named(e["data"].get("project"))})
            elif e["kind"] in querylog.KINDS:
                told.append({"at": e["at"], "kind": e["kind"], "project": named(e["data"].get("project")), "rank": e["data"].get("rank") if e["data"].get("on") == "search" else None, "link": e["data"].get("link")})
            elif e["kind"] in querylog.ASKS:
                told.append({"at": e["at"], "kind": e["kind"]})
        told += [{"at": r["created"], "kind": "answer", "found": r["found"], "response": r["id"]} for r in answers[v["id"]]]
        told.sort(key=lambda t: t["at"])
        # A page opened by clicking a result is told by the click.
        told = [t for i, t in enumerate(told) if not (t["kind"] == "project" and i and told[i - 1]["kind"] == "click" and told[i - 1]["link"] == "page" and told[i - 1]["project"] == t["project"])]
        return [t | {"at": t["at"].isoformat()} for t in told[:STORY]]

    described = [v["who"] for v in visits if v["who"]]

    def most(values) -> list[dict]:
        return [{"name": name, "visits": n} for name, n in Counter(x for x in values if x).most_common(LIST)]

    campus = Counter(w["campus"] for w in described)
    where = {
        "described": len(described),
        "campus": {"on": campus[True], "off": campus[False]},
        "places": most(w["place"] for w in described),
        "networks": most(w["network"] or (w["asn"] and f"AS{w['asn']}") for w in described),
        "browsers": most(w["browser"] and " on ".join(unversioned(x) for x in (w["browser"], w["os"]) if x) for w in described),
        "referrers": most(w["referrer"] for w in described),
        "unreferred": sum(1 for w in described if not w["referrer"]),
    }

    replayed = sorted(visits, key=lambda v: v["events"][-1]["at"], reverse=True)
    pages = max(1, -(-len(replayed) // PAGE))
    page = min(max(page, 1), pages)
    recent = replayed[(page - 1) * PAGE : page * PAGE]
    return {
        "visits": len(visits),
        "aside": {why: aside[why] for why in ("automated", "declared", "opened")} | {"signs": {sign: signs[sign] for sign in ("browser", "network", "idle")}},
        "searches": len(searches),
        "clicked": share(sum(bool(s["clicks"]) for s in searches), len(searches)),
        "nothing": share(sum(s["total"] == 0 for s in searches), len(searches)),
        "ms": round(statistics.median(took)) if took else None,
        "hourly": hourly,
        "over": over,
        "devices": dict(Counter(v["device"] or "unknown" for v in visits)),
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
        "recent": [
            {
                "at": v["events"][-1]["at"].isoformat(),
                "started": v["at"].isoformat(),
                "device": v["device"],
                "internal": any(e["internal"] for e in v["events"]),
                "who": v["who"],
                "story": story(v),
            }
            for v in recent
        ],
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
    got = read(os.environ.get("DATABASE_URL"), since)
    if got is None:
        return None
    events, responses, who = got
    return summarize(events, responses, since, now, internal, named, page, who)
