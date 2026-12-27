"""The query log: what visitors search, what they were shown and what they did with it.

Events go to one append-only Postgres table, events, when DATABASE_URL is set;
without it (development, scripts) nothing is logged. Each row is

- at: when the server recorded it
- visit: the random id a browser tab sends with its requests (see visit in
  frontend/src/telemetry.ts), kept in the tab's sessionStorage, so it links
  one tab's searches and clicks and ends when the tab closes. None for a
  request the frontend did not make, such as a script's or a crawler's.
- kind: "search", "project" (a project page was loaded), "passed" (how many
  visits only passed by, which have no rows of their own, see below),
  "crawled" (how many pages the crawler of CRAWLER opened, likewise), what the
  visitor did with a result: "click", "expand" (opened a clamped abstract) or
  "share", or what became of the feedback question the search page puts to
  a visitor (see Ask in frontend/src/feedback/Ask.tsx): "ask" (it came
  into view) or "dismiss" (the visitor closed it). An answer to it is a row
  of the feedback table (see feedback) with the same visit.
- internal: the visitor marked their browser as the site's own (opening
  /?internal=1 once sets it, /?internal=0 clears it), so that building and
  testing the site can be left out of what visitors do
- data: the rest, as JSON:
  - every kind: device ("mobile", "desktop" or "bot", read from the
    User-Agent, which is not kept) and sha, the commit the server runs
  - search: q as sent, source (the source filters chosen, empty for none;
    before 2026-11-25 the one chosen, or None), from, to, discipline (the ids of the
    disciplines chosen, empty for none), n, offset, total, results (the ids
    of the projects returned, in order), weaker (how many projects the
    query ranks as unlikely to be relevant, see search.Index.relevance, left
    out of total) and all (the visitor asked for them after the results, and
    total counts them too), both from 2026-12-18, sort ("relevance" or
    "recent", from 2026-12-18), verbatim (no word was matched as another,
    from 2026-12-20), ms (how long the search took), and
    from the browser seq (the search's number within the visit), shown (the
    seq of the results on screen when it was sent, None before any) and
    cause: "load" (the page opened on it, as from a link), "type", "name" (a
    name on a result was clicked), "complete" (a name completed in the
    search box, sent at once), "example" (the example query the empty search
    box showed, taken with Tab and sent at once), "filter", "page", "back" or
    "weaker" (the visitor asked for the weaker matches, or to leave them out
    again), "sort" (the visitor changed the order of the results),
    "verbatim" (the visitor asked for a word as typed, where the search had
    matched another) or "spelling" (the visitor took the word the search
    offered for one of theirs).
  - project: number (the share number asked for), project (its id, None if
    there is no such project) and similar (the ids listed under it)
  - click, expand, share: project, and where the result was, as on:
    "search" (among a search's results, with that search's seq and the
    result's rank in its whole ranking, from 1), "project" (the project a
    page is for) or "similar" (listed under it, with its rank there). A
    click adds link, "page" for the title, which opens the project's page,
    or else the source a link leaves the site for ("nurj-pdf" and the like
    for a file Prowl hosts), and record, the record or
    listing the link is for. An expand adds record, the abstract's.
  - ask, dismiss: seq (the number of the search whose results were on
    screen) and cause, why the question was put: "back" (the visitor came
    back from a link they followed out of a result) or "wait" (a search's
    results had been on screen for a while)
  - passed: visits (how many, the last of them at at) and home (whether they
    opened the home page as it is, or else with filters, another page or
    another order)
  - crawled: pages (how many, the last of them at at)

A search whose User-Agent is a bot's (see device) is not logged: crawlers
that run the page's scripts load it hundreds of thousands of times a day,
each load a search and a visit of its own. Nor, from 2026-12-27, is a
project's page a bot loads. Whatever else a bot does is logged, as device
"bot".

Nor, from 2026-12-27, is what one crawler that calls itself a browser does,
which CRAWLER tells by its User-Agent and CRAWLER_VIEW by the size of its
window: the pages it opens, of results and of projects, are only counted, and
the counts written as "crawled" events every TALLY seconds. No one else had
both in 630,000 visits. If a visitor ever does, they are logged from the first
thing they do beyond opening a page.

Nor, from 2026-12-26, is a visit that only passed by: it opened a page
of results with no words searched for, whatever its filters, page and order,
came from no other site, and did nothing more for HOLD seconds. Most visits
there were are a crawler's of this kind, which calls itself a browser. The
writer holds such a visit's search in memory, and writes it, as it came, ahead
of the next thing the visit does, feedback included. When its time is up, or
more than MAX_HELD are held, the visit is only counted, and the counts are
written as "passed" events every TALLY seconds; if it does something after
that, it is logged from there on, with its first seq missing. As the server
stops, the visits and counts it holds are written; if it is killed they are
lost, as the queue is.

Results update as a visitor types, so most searches are of a query half
typed. Every other one is logged, since each is a list of results someone
may have seen; which were the query a visitor settled on is for the analysis to say
(the last before a pause, a click or the visit's end). A request the next
keystroke aborts still reaches the server, so shown says which results were
really on screen: a search is seen if a later event of its visit names its
seq as shown, or as its own seq.

The page asks for the next page of results as a visitor nears the end of the
one before, with the cause "ahead". That isn't logged, as they have not asked
for it: once they do, the search is sent and logged as any other. The results
may be on screen before its answer comes, so shown and seq can name a search
that never reached the server.

The page sends a search or a project's page again when no answer comes, so
one whose answer was lost on the way is logged each time it reached the
server. A search sent again has the next seq, with the same q, cause and
shown: of its rows only the one whose answer came is seen. One that never
reached the server leaves no row, only a gap in the seqs.

Every event keeps the address its request came from (ip, the visitor's, not
Cloudflare's), and the visits table keeps, once a visit, what its requests
say of it: its address, User-Agent, where Cloudflare places the address and
whose network it is, and the browser's time zone, language, screen and
referrer (see visitors, which describes each column). A visit gets its row
with its first event, or with its first feedback; the browser's fields fill
in from a later request where the first lacked them. No cookie is stored.
Queries often name people, and the addresses and places say who many of
them are, so the log is private: it stays in the database, never in this
repository. Nothing is deleted from it.

Logging must never slow or break a search: put() only adds to a bounded queue
that one thread writes from. While the database is unreachable the queue
holds up to MAX_QUEUE events, and those that arrive when it is full are
dropped.

Usage: python -m querylog export [--days N]
prints the log as JSON lines, oldest first, and python -m querylog visits
[--days N] the visits table. The database is reachable only inside the
Railway project, so run it in the deployed service:
railway ssh --service web python -m querylog export --days 7
"""

import argparse
import contextlib
import itertools
import json
import os
import queue
import re
import sys
import threading
import time
from collections import OrderedDict
from datetime import UTC, datetime

import visitors

KINDS = ("click", "expand", "share")  # what a browser may report of a result; the server writes search and project
ASKS = ("ask", "dismiss")  # what a browser may report of the feedback question
ASK_CAUSES = ("back", "wait")
PLACES = ("search", "project", "similar")
MAX_QUEUE = 10_000
BATCH = 500
# Browser events accepted a minute, over all visitors: the endpoint is open,
# so this bounds what a flood can write.
MAX_REPORTS = 600
REMEMBERED = 100_000  # visits whose row the writer knows to be whole
# What the search of the home page as it is asks for.
HOME = {"source": [], "from": None, "to": None, "discipline": [], "offset": 0, "all": False, "sort": "relevance", "verbatim": False}
# A crawler that opens every page of the filtered search, from tens of thousands
# of addresses. Its Chrome was 159 in December 2026; any version is taken, as it
# will be updated.
CRAWLER = re.compile(r"Mozilla/5\.0 \(X11; Linux x86_64\) AppleWebKit/537\.36 \(KHTML, like Gecko\) Chrome/\d+\.0\.0\.0 Safari/537\.36")
CRAWLER_VIEW = "1919x992"
HOLD = 30 * 60  # seconds a visit that may only be passing is held
TALLY = 10 * 60  # seconds between the counts of those let go
MAX_HELD = 10_000  # such visits, at about 2.5 KB each and 5 at most

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at timestamptz NOT NULL,
    visit text,
    kind text NOT NULL,
    internal boolean NOT NULL,
    data jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS events_at ON events (at);
CREATE INDEX IF NOT EXISTS events_visit ON events (visit, at);
ALTER TABLE events ADD COLUMN IF NOT EXISTS ip inet;
CREATE TABLE IF NOT EXISTS visits (
    visit text PRIMARY KEY,
    first timestamptz NOT NULL,
    ip inet,
    edge boolean NOT NULL,
    user_agent text,
    city text,
    region text,
    region_code text,
    country text,
    continent text,
    postal text,
    latitude double precision,
    longitude double precision,
    cf_timezone text,
    asn bigint,
    timezone text,
    language text,
    screen text,
    view text,
    referrer text
);
ALTER TABLE visits ADD COLUMN IF NOT EXISTS bot boolean;
ALTER TABLE visits ADD COLUMN IF NOT EXISTS platform text;
ALTER TABLE visits ADD COLUMN IF NOT EXISTS platform_version text;
ALTER TABLE visits ADD COLUMN IF NOT EXISTS model text;
ALTER TABLE visits ADD COLUMN IF NOT EXISTS brands text;
"""
EVENT_INSERT = "INSERT INTO events (at, visit, kind, internal, data, ip) VALUES (%s, %s, %s, %s, %s, %s)"
# A visit's first row stands; the browser's fields fill in where it lacked them.
FILL = ("timezone", "language", "screen", "view", "referrer", "platform", "platform_version", "model", "brands")
VISIT_INSERT = (
    f"INSERT INTO visits (visit, first, {', '.join(visitors.FIELDS)}) VALUES ({', '.join(['%s'] * (len(visitors.FIELDS) + 2))}) "
    # A search written after being held may be the visit's first after all.
    f"ON CONFLICT (visit) DO UPDATE SET first = LEAST(visits.first, EXCLUDED.first), {', '.join(f'{c} = COALESCE(visits.{c}, EXCLUDED.{c})' for c in FILL)}"
)

VISIT = re.compile(r"[A-Za-z0-9_-]{8,40}")
ID = re.compile(r"[a-z_]+-\d{4}-\d+")
LINK = re.compile(r"[a-z_-]{1,20}")
BOT = re.compile(r"bot|crawl|spider|slurp|preview|facebookexternalhit|curl|wget|python|httpx|headless", re.IGNORECASE)
MOBILE = re.compile(r"Mobi|Android|iPhone|iPad")


def device(user_agent: str | None) -> str:
    """What a User-Agent says made a request: "bot" for none at all or one
    with any of BOT's words, which crawlers, link previews and scripts name
    themselves with; else "mobile" or "desktop"."""
    if not user_agent or BOT.search(user_agent):
        return "bot"
    return "mobile" if MOBILE.search(user_agent) else "desktop"


def visit(value: str | None) -> str | None:
    """A visit id as the frontend makes them, or None for anything else."""
    return value if value and VISIT.fullmatch(value) else None


def number(value) -> int | None:
    """A count a browser sent (a seq or a rank), or None for anything else."""
    if isinstance(value, str) and value.isdigit():
        value = int(value)
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 10**9 else None


def report(body: bytes, known: set[str]) -> tuple[str | None, str, bool, dict, str | None] | None:
    """A browser's report of what a visitor did with a result, or of what
    became of the feedback question, as put() takes it, with the report's
    client field for visitors.request; or None when it is neither: the
    endpoint is open to anyone, so only the fields above are kept, each
    checked, and a result's project and record must be among known, the ids
    of the site's records and listings."""
    try:
        sent = json.loads(body)
    except ValueError:
        return None
    if not isinstance(sent, dict):
        return None
    if sent.get("kind") in ASKS:
        cause = sent.get("cause")
        data = {"seq": number(sent.get("seq")), "cause": cause if cause in ASK_CAUSES else None}
        return visit(sent.get("visit")), sent["kind"], sent.get("internal") is True, data, client(sent)
    if sent.get("kind") not in KINDS:
        return None
    if not isinstance(sent.get("project"), str) or sent["project"] not in known or sent.get("on") not in PLACES:
        return None
    data = {"project": sent["project"], "on": sent["on"], "seq": number(sent.get("seq")), "rank": number(sent.get("rank"))}
    if sent["kind"] != "share":
        record = sent.get("record")
        data["record"] = record if isinstance(record, str) and record in known else None
    if sent["kind"] == "click":
        link = sent.get("link")
        if not isinstance(link, str) or not LINK.fullmatch(link):
            return None
        data["link"] = link
    return visit(sent.get("visit")), sent["kind"], sent.get("internal") is True, data, client(sent)


def client(sent: dict) -> str | None:
    value = sent.get("client")
    return value if isinstance(value, str) else None


def passing(row: tuple | None, visiting: tuple | None) -> bool:
    """Whether an event and its visit's row are all there would be of a visit
    that is only passing: the search its page opened on, its first, without a
    word in it, by a person's browser as far as can be told, and no site that
    linked to it."""
    if not row or not visiting or row[2] != "search" or row[3] or visiting[2 + visitors.FIELDS.index("referrer")]:
        return False
    data = json.loads(row[4])
    return data["device"] in ("mobile", "desktop") and (data.get("q"), data.get("seq"), data.get("shown"), data.get("cause")) == ("", 1, None, "load")


def crawled(row: tuple | None, visiting: tuple | None) -> bool:
    """Whether an event is one the crawler of CRAWLER makes: a page it
    opened, or the feedback question coming into view as it stayed there."""
    if not row or not visiting or row[3]:
        return False
    agent, view = (visiting[2 + visitors.FIELDS.index(f)] for f in ("user_agent", "view"))
    if view != CRAWLER_VIEW or not agent or not CRAWLER.fullmatch(agent):
        return False
    return row[2] in ("project", "ask") or (row[2] == "search" and json.loads(row[4]).get("cause") == "load")


class QueryLog:
    def __init__(self) -> None:
        self.url = os.environ.get("DATABASE_URL")
        self.sha = os.environ.get("RAILWAY_GIT_COMMIT_SHA")
        self.queue: queue.Queue = queue.Queue(MAX_QUEUE)
        self.reports = (0, 0)  # the minute being counted, and the browser events accepted in it
        self.whole: OrderedDict[str, None] = OrderedDict()  # visits whose row has the browser's fields
        self.held: OrderedDict[str, tuple] = OrderedDict()  # passing visits, each its event and row, and since when, oldest first
        self.passed: dict[tuple, tuple] = {}  # visits let go and not yet written, by device and home: how many, and when the last came
        self.crawled: tuple | None = None  # pages the crawler opened, not yet written: how many, and when the last was
        self.tallied = time.monotonic()  # when those were last written
        self.stopping = False  # whether the writer has been told to stop
        self.thread = None
        if self.url:
            self.thread = threading.Thread(target=self.write, name="querylog", daemon=True)
            self.thread.start()

    def put(self, visit: str | None, kind: str, internal: bool, user_agent: str | None, data: dict, who: dict | None = None) -> None:
        """Queue an event, with what visitors.request says of its visitor
        (who); dropped when logging is off, when it is a bot's search or a
        project's page a bot loaded, or when the queue is full."""
        by = device(user_agent)
        if not self.thread or (kind in ("search", "project") and by == "bot"):
            return
        at = datetime.now(UTC)
        row = (at, visit, kind, internal, json.dumps(data | {"device": by, "sha": self.sha}), who and who["ip"])
        self.enqueue(row, at, visit, who)

    def seen(self, visit: str | None, who: dict) -> None:
        """Record what a request that is not an event (a feedback part) says
        of its visit, if the visit has no row yet."""
        if self.thread:
            self.enqueue(None, datetime.now(UTC), visit, who)

    def enqueue(self, row: tuple | None, at: datetime, visit: str | None, who: dict | None) -> None:
        """Queue an event's row and its visit's, the latter only while the
        writer has not seen the visit whole."""
        visiting = (visit, at, *(who[f] for f in visitors.FIELDS)) if visit and who and visit not in self.whole else None
        if row is None and visiting is None:
            return
        try:
            self.queue.put_nowait((row, visiting))
        except queue.Full:
            pass

    def allow_report(self) -> bool:
        """Whether one more browser event fits in this minute's MAX_REPORTS."""
        minute = int(time.monotonic() // 60)
        counted, n = self.reports
        if counted != minute:
            n = 0
        self.reports = (minute, n + 1)
        return n < MAX_REPORTS

    def close(self) -> None:
        """Write what is queued and stop, waiting a few seconds at most."""
        if self.thread:
            with contextlib.suppress(queue.Full):  # it stays full while the database cannot be reached
                self.queue.put(None, timeout=5)
                self.thread.join(timeout=5)

    def write(self) -> None:
        """The writer thread: makes the tables, then stores events and
        their visits' rows in batches. While the database cannot be reached
        it keeps its batch and tries again, the queue holding what arrives
        meanwhile, but only once more as the server stops; a row the database
        refuses is dropped."""
        import psycopg

        conn, batch, failures = None, [], 0
        while True:
            try:
                if conn is None:
                    conn = psycopg.connect(self.url, autocommit=True, connect_timeout=10)
                    conn.execute(SCHEMA)
                if batch and self.landed(conn, batch):
                    batch, failures = [], 0
                if not batch and self.stopping:
                    batch = self.leave()
                    if not batch:
                        return
                elif not batch:
                    batch = self.let_go(conn) or self.hold(self.take())
                self.record(conn, batch)
                batch, failures = [], 0
            except (psycopg.Error, OSError) as e:
                # Never the events themselves: they hold what people searched.
                print(f"querylog: {type(e).__name__} with {len(batch)} events to write", file=sys.stderr, flush=True)
                if conn is not None:
                    with contextlib.suppress(psycopg.Error, OSError):
                        conn.close()
                    conn = None
                failures += 1
                if self.stopping and failures > 1:
                    return
                time.sleep(0 if self.stopping else min(60, 5 * failures))

    def hold(self, batch: list) -> list:
        """What to write of a batch just taken: all but what the crawler did,
        which is counted, and the passing visits, which are held, each written
        ahead of the next item of its visit."""
        out = []
        for item in batch:
            if item is None:
                self.stopping = True
                continue
            row, visiting = item
            visit = row[1] if row else visiting[0]
            if visit in self.held:
                out.append(self.held.pop(visit)[0])
            elif crawled(row, visiting):
                if row[2] != "ask":
                    self.crawled = (self.crawled or (0,))[0] + 1, row[0]
                continue
            elif passing(row, visiting):
                self.held[visit] = item, time.monotonic()
                continue
            out.append(item)
        return out

    def let_go(self, conn) -> list:
        """Count the visits held for HOLD seconds, and the oldest beyond
        MAX_HELD, and return what is to be written of it: the counts, when it
        is time, and any search whose visit has a row after all, having done
        something before this server started or on another one."""
        over, since = len(self.held) - MAX_HELD, time.monotonic() - HOLD
        due = [visit for i, (visit, (_, at)) in enumerate(itertools.islice(self.held.items(), BATCH)) if i < over or at <= since]
        known = {visit for (visit,) in conn.execute("SELECT visit FROM visits WHERE visit = ANY(%s)", (due,))} if due else ()
        out = []
        for visit in due:
            item, _ = self.held.pop(visit)
            if visit in known:
                out.append(item)
                continue
            at, data = item[0][0], json.loads(item[0][4])
            key = data["device"], all(data.get(name) == value for name, value in HOME.items())
            self.passed[key] = self.passed.get(key, (0,))[0] + 1, at
        return out + (self.tally() if time.monotonic() - self.tallied >= TALLY else [])

    def leave(self) -> list:
        """What is left to write as the server stops, a batch at a time: the
        visits held, then the counts."""
        held = [self.held.popitem(last=False)[1][0] for _ in range(min(BATCH, len(self.held)))]
        return held or self.tally()

    def tally(self) -> list:
        """The counts as "passed" and "crawled" events, begun again from none.
        Each has a time of its own, for landed to know it by."""
        counts, self.passed, self.tallied = self.passed, {}, time.monotonic()
        out = [(at, "passed", {"visits": n, "home": home, "device": by}) for (by, home), (n, at) in counts.items()]
        if self.crawled:
            (n, at), self.crawled = self.crawled, None
            out.append((at, "crawled", {"pages": n, "device": "desktop"}))
        return [((at, None, kind, False, json.dumps(data | {"sha": self.sha}), None), None) for at, kind, data in out]

    def record(self, conn, items: list[tuple]) -> None:
        """Store events and their visits' rows, one row a visit: its first,
        filled in from the rest if it lacks the browser's fields."""
        timezone = 2 + visitors.FIELDS.index("timezone")
        firsts: dict[str, list] = {}
        for _, v in items:
            if v is None:
                continue
            if v[0] not in firsts:
                firsts[v[0]] = list(v)
            elif (got := firsts[v[0]])[timezone] is None:
                for c in FILL:
                    i = 2 + visitors.FIELDS.index(c)
                    got[i] = got[i] if got[i] is not None else v[i]
        stored = self.store(conn, [row for row, _ in items if row is not None], [tuple(v) for v in firsts.values()])
        for v in stored:
            if v[timezone] is not None:
                self.whole[v[0]] = None
                if len(self.whole) > REMEMBERED:
                    self.whole.popitem(last=False)

    def store(self, conn, events: list[tuple], visits: list[tuple]) -> list[tuple]:
        """Write a batch's events and its visits' rows in one transaction, and
        return the visits' rows the database took. A connection lost partway
        leaves none of the batch stored, or, lost while the commit is under
        way, all of it (see landed). A deadlock, likeliest while a deploy's
        two containers both write, leaves none of it and the connection good:
        the batch is written again at once, as the server may be stopping."""
        import psycopg

        if not events and not visits:
            return []
        for tries_left in (2, 1, 0):
            try:
                with conn.transaction(), conn.cursor() as cur:
                    if events:
                        cur.executemany(EVENT_INSERT, events)
                    if visits:
                        cur.executemany(VISIT_INSERT, visits)
                return visits
            except psycopg.errors.DeadlockDetected:
                if not tries_left:
                    raise
            except psycopg.OperationalError:
                raise
            except psycopg.DatabaseError:  # a row was refused: again, without it
                with conn.transaction():
                    self.insert(conn, EVENT_INSERT, events, "an event")
                    return self.insert(conn, VISIT_INSERT, visits, "a visit")

    @staticmethod
    def landed(conn, batch: list) -> bool:
        """Whether a batch about to be sent again was stored after all, the
        connection lost before the database could say so. Any one of its
        events tells, known by its time, which is to the microsecond."""
        times = [row[0] for row, _ in batch if row is not None]
        return conn.execute("SELECT EXISTS (SELECT FROM events WHERE at = ANY(%s))", (times,)).fetchone()[0]

    def insert(self, conn, sql: str, rows: list[tuple], what: str) -> list[tuple]:
        """Write rows as part of an open transaction, leaving out those the
        database refuses, and return the rest. Rows are tried together, each
        try behind a savepoint, and in halves where one of them is refused."""
        import psycopg

        if not rows:
            return []
        try:
            with conn.transaction(), conn.cursor() as cur:
                cur.executemany(sql, rows)
            return rows
        except psycopg.OperationalError:
            raise
        except psycopg.DatabaseError as e:
            if len(rows) == 1:
                print(f"querylog: dropped {what} ({type(e).__name__})", file=sys.stderr, flush=True)
                return []
        half = len(rows) // 2
        return self.insert(conn, sql, rows[:half], what) + self.insert(conn, sql, rows[half:], what)

    def take(self) -> list:
        """The next events to write, waiting up to a minute for the first;
        None among them asks the writer to stop."""
        try:
            batch = [self.queue.get(timeout=60)]
        except queue.Empty:
            return []
        try:
            while len(batch) < BATCH:
                batch.append(self.queue.get_nowait())
        except queue.Empty:
            pass
        return batch


def export(days: int | None) -> None:
    import psycopg

    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Set DATABASE_URL to the log's database.")
    where = "WHERE at >= now() - make_interval(days => %s)" if days is not None else ""
    with psycopg.connect(url) as conn, conn.cursor(name="export") as cur:
        cur.execute(f"SELECT at, visit, kind, internal, host(ip), data FROM events {where} ORDER BY at, id", (days,) if days is not None else None)
        for at, visit_id, kind, internal, ip, data in cur:
            print(json.dumps({"at": at.isoformat(), "visit": visit_id, "kind": kind, "internal": internal, "ip": ip} | data, ensure_ascii=False))


def export_visits(days: int | None) -> None:
    import psycopg
    from psycopg.rows import dict_row

    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Set DATABASE_URL to the log's database.")
    where = "WHERE first >= now() - make_interval(days => %s)" if days is not None else ""
    with psycopg.connect(url, row_factory=dict_row) as conn, conn.cursor(name="visits") as cur:
        cur.execute(f"SELECT * FROM visits {where} ORDER BY first", (days,) if days is not None else None)
        for row in cur:
            print(json.dumps(row | {"first": row["first"].isoformat(), "ip": row["ip"] and str(row["ip"])}, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    exporting = commands.add_parser("export", help="print the log as JSON lines, oldest first")
    exporting.add_argument("--days", type=int, help="only the last N days")
    listing = commands.add_parser("visits", help="print the visits table as JSON lines, oldest first")
    listing.add_argument("--days", type=int, help="only visits begun in the last N days")
    args = parser.parse_args()
    (export if args.command == "export" else export_visits)(args.days)


if __name__ == "__main__":
    main()
