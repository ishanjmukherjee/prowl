"""The query log's old page loads, compressed, in a table of the same database.

Nearly all the query log's rows are visits that opened a page and did nothing
more, and nearly all of those are crawlers'. They are worth keeping, as they
say what crawlers search for, but not at a hundred megabytes of disk a day,
and the analytics page reads none of them. So each day, once it is KEEP days
over, its searches and project pages of visits that did nothing else, and
those visits' rows of the visits table, move from the query log's tables (see
querylog) to the archive table, at about a tenth of the size. A visit that did
anything the analytics page counts (analytics.ACTED), or left feedback, stays
where it is whole.

The archive table has a row for each day (UTC) and table archived, even when
nothing was: n, how many rows it holds, and body, those rows as JSON lines
under xz, in the order they were logged. The rows are deleted from the log in
the transaction that stores their copy, so they are always in exactly one of
the two. Postgres gives the space they leave to the rows that follow, and not
back to the disk, so the log stops growing rather than shrinks.

What is archived can't be queried in place, only read out a day at a time. A
visit that is still open after KEEP days and does something then has its later
events in the log and its first ones here.

Usage: python -m archive events|visits [--since YYYY-MM-DD] [--until YYYY-MM-DD]
prints the days archived, both ends included, as JSON lines in the shape
python -m querylog export and visits print. Run it in the deployed service, as
those are:
railway ssh --service web python -m archive events --since 2026-12-24
Like the rest of the log it is private.
"""

import argparse
import json
import lzma
import os
import sys
import threading
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import analytics
import feedback
import querylog

KEEP = 7  # days left in the log as they are, for looking into what crawlers do now
FIRST_LOOK = 600  # seconds after the server starts, so that a deploy is over
EVERY = 3600  # seconds between looks for a day to archive
PRESET = 4  # of xz: a day takes some 13 seconds, and a sixth less room than under gzip
LOCK = 7_216_944  # any number no other advisory lock of the database has

SCHEMA = """
CREATE TABLE IF NOT EXISTS archive (
    day date NOT NULL,
    kept text NOT NULL,
    n integer NOT NULL,
    body bytea NOT NULL,
    PRIMARY KEY (day, kept)
);
ALTER TABLE archive ALTER COLUMN body SET STORAGE EXTERNAL;
"""

# The visits that stay in the log.
STAY = f"""
WITH stay AS MATERIALIZED (
    SELECT visit FROM events WHERE {analytics.ACTED} AND visit IS NOT NULL
    UNION SELECT visit FROM feedback WHERE visit IS NOT NULL
)
"""
MOVE = {
    "events": f"""{STAY}
        DELETE FROM events e WHERE at >= %s AND at < %s AND kind IN ('search', 'project') AND ({analytics.ACTED}) IS NOT TRUE
        AND NOT EXISTS (SELECT FROM stay WHERE stay.visit = e.visit)
        RETURNING id, row_to_json(e)::text""",
    "visits": f"""{STAY}
        DELETE FROM visits v WHERE first >= %s AND first < %s
        AND NOT EXISTS (SELECT FROM stay WHERE stay.visit = v.visit)
        RETURNING (first, visit)::text, row_to_json(v)::text""",
}


def due(conn, now: datetime) -> date | None:
    """The first day not archived yet, if it is KEEP days over."""
    done, began = conn.execute("SELECT (SELECT max(day) FROM archive), (SELECT min(at) FROM events)").fetchone()
    if done is None and began is None:
        return None
    day = done + timedelta(days=1) if done else began.astimezone(UTC).date()
    return day if day < now.astimezone(UTC).date() - timedelta(days=KEEP) else None


def move(conn, day: date) -> dict[str, int]:
    """Move a day's page loads to the archive, in the open transaction, and
    return how many rows of each table went."""
    start = datetime(day.year, day.month, day.day, tzinfo=UTC)
    counts = {}
    for table, sql in MOVE.items():
        rows = sorted(conn.execute(sql, (start, start + timedelta(days=1))).fetchall())
        lines = "".join(line + "\n" for _, line in rows).encode()
        body = lzma.compress(lines, preset=PRESET)
        if lzma.decompress(body) != lines:
            raise ValueError(f"{table} of {day} did not come back from xz as they were")
        conn.execute("INSERT INTO archive (day, kept, n, body) VALUES (%s, %s, %s, %s)", (day, table, len(rows), body))
        counts[table] = len(rows)
    return counts


def catch_up(url: str, now: datetime | None = None, stop: threading.Event | None = None) -> list[date]:
    """Archive every day that is due, each in a transaction of its own, and
    return them. While another server is at it (a deploy's two overlap) this
    one leaves it to that."""
    import psycopg

    days = []
    with psycopg.connect(url, autocommit=True, connect_timeout=10) as conn:
        for schema in (querylog.SCHEMA, feedback.SCHEMA, SCHEMA):
            conn.execute(schema)
        while not (stop and stop.is_set()):
            with conn.transaction():
                if not conn.execute("SELECT pg_try_advisory_xact_lock(%s)", (LOCK,)).fetchone()[0]:
                    break
                day = due(conn, now or datetime.now(UTC))
                if day is None:
                    break
                counts = move(conn, day)
            days.append(day)
            print(f"archive: {day}, " + " and ".join(f"{n} {table}" for table, n in counts.items()), file=sys.stderr, flush=True)
    return days


class Archiver:
    """Archives what is due, for as long as the server runs."""

    def __init__(self) -> None:
        self.url = os.environ.get("DATABASE_URL")
        self.stop = threading.Event()
        if self.url:
            threading.Thread(target=self.run, name="archive", daemon=True).start()

    def run(self) -> None:
        import psycopg

        wait = FIRST_LOOK
        while not self.stop.wait(wait):
            wait = EVERY
            try:
                catch_up(self.url, stop=self.stop)
            except (psycopg.Error, OSError, ValueError, MemoryError) as e:
                # Never the rows themselves: they hold what people searched.
                print(f"archive: {type(e).__name__}, to be tried again in {EVERY} seconds", file=sys.stderr, flush=True)

    def close(self) -> None:
        """Begin no other day. One under way is left to finish or, if the
        server ends first, is undone and archived by the next."""
        self.stop.set()


def read(conn, table: str, since: date | None = None, until: date | None = None) -> Iterator[dict]:
    """The rows archived from a table on these days, oldest first."""
    days = conn.execute(
        "SELECT day FROM archive WHERE kept = %s AND (%s::date IS NULL OR day >= %s) AND (%s::date IS NULL OR day <= %s) ORDER BY day",
        (table, since, since, until, until),
    ).fetchall()
    for (day,) in days:
        body = conn.execute("SELECT body FROM archive WHERE kept = %s AND day = %s", (table, day)).fetchone()[0]
        for line in lzma.decompress(body).splitlines():
            row = json.loads(line)
            if table == "events":
                row = {k: row[k] for k in ("at", "visit", "kind", "internal", "ip")} | row["data"]
            yield row


def main() -> None:
    import psycopg

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("table", choices=list(MOVE))
    parser.add_argument("--since", type=date.fromisoformat, help="the first day, UTC")
    parser.add_argument("--until", type=date.fromisoformat, help="the last day, UTC")
    args = parser.parse_args()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Set DATABASE_URL to the log's database.")
    with psycopg.connect(url, autocommit=True) as conn:
        for row in read(conn, args.table, args.since, args.until):
            print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
