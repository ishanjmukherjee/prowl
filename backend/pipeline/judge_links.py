"""Batch candidate pairs from pipeline.link_candidates for agents to judge, and merge their verdicts into data/links.jsonl.

--batches reads a candidates file (one {a, b} pair of full records per
line) and writes batches of items for pipeline.agy: each pair as {id:
"A|B", matched, years_apart, a, b}, its records without what a reader
cannot use (urls, PDF pages, and full text where an abstract stands for
it; text kept is cut to TEXT_LIMIT characters). --merge reads the results
({id, verdict, confidence, reason} per pair) and appends each as a link
with method "llm", skipping pairs data/links.jsonl already judges.

Usage:
  uv run python -m pipeline.judge_links --batches CANDIDATES DIR [--size 25]
  uv run python -m pipeline.judge_links --merge RESULTS ...
"""

import argparse
import json
from pathlib import Path

from pipeline.link_candidates import may_be_one, students
from pipeline.projects import LINKS

TEXT_LIMIT = 4000


def trim(r: dict) -> dict:
    out = {k: v for k, v in r.items() if k not in ("url", "page", "text") and v not in (None, {}, [])}
    if r.get("text") and not r.get("abstract"):
        out["text"] = r["text"][:TEXT_LIMIT]
    return out


def item(a: dict, b: dict) -> dict:
    matched = [f"{x['first']} {x['last']} = {y['first']} {y['last']}" for x in students(a) for y in students(b) if may_be_one(x, y)]
    return {"id": f"{a['id']}|{b['id']}", "matched": matched, "years_apart": b["year"] - a["year"], "a": trim(a), "b": trim(b)}


def batches(candidates: Path, outdir: Path, size: int) -> None:
    items = [item(p["a"], p["b"]) for p in map(json.loads, candidates.open())]
    outdir.mkdir(parents=True, exist_ok=True)
    for n in range(0, len(items), size):
        with (outdir / f"{n // size:03d}.jsonl").open("w") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in items[n : n + size])
    print(f"{len(items)} pairs in {(len(items) + size - 1) // size} batches")


def merge(paths: list[Path]) -> None:
    judged = {frozenset((link["a"], link["b"])) for link in map(json.loads, LINKS.open())}
    added = 0
    with LINKS.open("a") as f:
        for path in paths:
            for v in map(json.loads, path.open()):
                a, b = v["id"].split("|")
                if frozenset((a, b)) in judged:
                    continue
                judged.add(frozenset((a, b)))
                f.write(json.dumps({"a": a, "b": b, "relation": v["verdict"], "confidence": v["confidence"], "method": "llm", "reason": v["reason"]}, ensure_ascii=False) + "\n")
                added += 1
    print(f"{added} links added")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--batches", nargs=2, type=Path, metavar=("CANDIDATES", "DIR"))
    parser.add_argument("--size", type=int, default=25)
    parser.add_argument("--merge", nargs="+", type=Path, metavar="RESULTS")
    args = parser.parse_args()
    if args.batches:
        batches(*args.batches, args.size)
    if args.merge:
        merge(args.merge)


if __name__ == "__main__":
    main()
