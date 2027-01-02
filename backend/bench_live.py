"""Time searches against a running server from outside, for comparing a deploy
with the one before it.

The query log keeps each search's own time (its ms) but is private; this
measures what a visitor waits for, less the network. Each query is sent
twice (its first page, then its second) with a health check before each, on
one kept-alive connection, and a search's time is its time to first byte
less the health check's. The User-Agent names httpx, so the server logs
none of these searches (see querylog.BOT).

Usage: uv run python bench_live.py [--base https://prowl.nu] [--rounds 2]
"""

import argparse
import statistics
import time

import httpx

QUERIES = [
    "machine learning for protein folding",
    "climate change policy in chicago",
    "jazz improvisation",
    "voting rights",
    "soil bacteria",
    "opera",
    "neural networks",
    "poetry and memory",
    "ocean acidification",
    "microfinance in kenya",
    "dance therapy",
    "CRISPR",
    "urban heat islands",
    "medieval manuscripts",
    "solar cells perovskite",
    "child language acquisition",
    "gentrification",
    "Alzheimer's disease",
    "documentary film",
    "game theory auctions",
]


def timed(client: httpx.Client, path: str) -> float:
    start = time.perf_counter()
    with client.stream("GET", path) as resp:
        resp.raise_for_status()
        first = time.perf_counter()
        resp.read()
    return (first - start) * 1000


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="https://prowl.nu")
    parser.add_argument("--rounds", type=int, default=2)
    args = parser.parse_args()
    server = []
    with httpx.Client(base_url=args.base, timeout=60) as client:
        commit = client.get("/api/health").json().get("commit")
        for _ in range(args.rounds):
            for q in QUERIES:
                for offset in (0, 20):
                    health = timed(client, "/api/health")
                    search = timed(client, f"/api/site/search?q={q}&n=20&offset={offset}")
                    server.append(search - health)
    server.sort()
    print(f"{args.base} at {(commit or 'unknown commit')[:7]}: {len(server)} searches, server time median {statistics.median(server):.0f} ms, "
          f"p90 {server[int(0.9 * len(server))]:.0f} ms, max {server[-1]:.0f} ms")


if __name__ == "__main__":
    main()
