"""Download DB-IP's free table of networks into data/raw/dbip/, and write the names of their owners to data/asn_names.tsv.gz.

Cloudflare tells the app which network (autonomous system, by number) each
visitor connects from (see visitors), but not whose network it is. DB-IP's
"IP to ASN Lite" table gives each block of addresses its network's number
and owner's name, so the analytics page can say "Northwestern University",
"Comcast Cable Communications, LLC" or "Amazon.com, Inc." where Cloudflare
gave 103, 7922 or 16509.

Saved: dbip-asn-lite-YYYY-MM.csv.gz, the month's table as published at
download.db-ip.com, a row per block (first address, last address, number,
name). DB-IP publishes a new one each month and keeps few old ones, so a
month once saved is kept.

Written: data/asn_names.tsv.gz, one "number<TAB>name" line per network, from
the newest saved table, about a megabyte; the app reads it at start.

DB-IP licenses the table under CC BY 4.0, which asks that what shows its data
credit "IP Geolocation by DB-IP" with a link to https://db-ip.com; the
analytics page does.

Usage: uv run python -m pipeline.fetch_dbip [--month YYYY-MM] [--refresh]
"""

import argparse
import csv
import gzip
import io
from datetime import UTC, datetime
from pathlib import Path

from pipeline.download import RAW, Manifest

SOURCE = "dbip"
URL = "https://download.db-ip.com/free/dbip-asn-lite-{month}.csv.gz"
NAMES = Path(__file__).resolve().parents[2] / "data" / "asn_names.tsv.gz"


def names(table: Path) -> dict[int, str]:
    """Each network's number and its owner's name, from a saved table."""
    out: dict[int, str] = {}
    with gzip.open(table, "rt", encoding="utf-8", newline="") as fh:
        for first, last, number, name in csv.reader(fh):
            out.setdefault(int(number), " ".join(name.split()))
    return out


def write(table: Path) -> None:
    lines = io.StringIO()
    for number, name in sorted(names(table).items()):
        lines.write(f"{number}\t{name}\n")
    # mtime=0 so the same table always gives the same bytes.
    NAMES.write_bytes(gzip.compress(lines.getvalue().encode(), mtime=0))
    print(f"{NAMES.name}: {lines.getvalue().count(chr(10))} networks, from {table.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--month", default=datetime.now(UTC).strftime("%Y-%m"), help="the month's table to save (default: this month's)")
    parser.add_argument("--refresh", action="store_true", help="refetch a saved table")
    args = parser.parse_args()
    m = Manifest(SOURCE)
    rel = f"dbip-asn-lite-{args.month}.csv.gz"
    m.save(rel, URL.format(month=args.month), refresh=args.refresh, check=lambda b: b.startswith(b"\x1f\x8b"))
    m.write()
    write(max((RAW / SOURCE).glob("dbip-asn-lite-*.csv.gz")))


if __name__ == "__main__":
    main()
