"""Batch the Academic Year URG projects that need a card, and merge the cards agents write into data/generated/ay_urg_cards.jsonl.

A project with AY URG grants (see pipeline.projects) needs an AY URG card
when no card of another source stands for it: a SURG grant's, a poster's, a
thesis's, a NURJ paper's or a fellowship's that is not a skip. Projects an
AY URG joined to such a card are shown and found through that card, and the
grant adds its record to them.

--batches writes the projects that need a card and have none for pipeline.agy,
each as {id, grants, others}: id is the project's first AY URG, grants its
AY URGs, others its other records, all without urls and PDF pages (see
pipeline.judge_links.trim). --merge reads the agents' results and writes
each as a card or skip in the shape of the other generated card files, under
the project's title (None when no record prints one), with acronyms as a
map; a card whose project prints no title keeps its made_title. Without
either, it counts the projects that need a card and those that have one.

Usage: uv run python -m pipeline.ay_urg_cards [--batches DIR [--size 20]] [--merge RESULTS ...]
"""

import argparse
import json
from pathlib import Path

from pipeline import records
from pipeline.common import components
from pipeline.judge_links import trim
from pipeline.projects import GENERATED, load_projects, same_links
from pipeline.records import DATA_DIR

CARDS = DATA_DIR / GENERATED / "ay_urg_cards.jsonl"


def needing() -> list[list[dict]]:
    """The projects with AY URGs that no other source's card stands for, each
    as its records, AY URGs first, by id."""
    recs = {r["id"]: r for r in records.load()}
    carded = {r["id"] for p in load_projects() if any(not c["owner"].startswith("ayurg-") for c in p["cards"]) for r in p["records"]}
    out = []
    for group in components(list(recs), same_links()):
        rs = sorted((recs[i] for i in group), key=lambda r: (r["source"] != "ay_urg", r["id"]))
        if rs[0]["source"] == "ay_urg" and not any(r["id"] in carded for r in rs):
            out.append(rs)
    return sorted(out, key=lambda rs: rs[0]["id"])


def title(rs: list[dict]) -> str | None:
    return next((r["title"] for r in rs if r["title"]), None)


def existing() -> dict[str, dict]:
    return {c["id"]: c for c in map(json.loads, CARDS.open())} if CARDS.exists() else {}


def batches(outdir: Path, size: int) -> None:
    have = existing()
    todo = [rs for rs in needing() if rs[0]["id"] not in have]
    items = [{"id": rs[0]["id"], "grants": [trim(r) for r in rs if r["source"] == "ay_urg"], "others": [trim(r) for r in rs if r["source"] != "ay_urg"]} for rs in todo]
    outdir.mkdir(parents=True, exist_ok=True)
    for n in range(0, len(items), size):
        with (outdir / f"{n // size:03d}.jsonl").open("w") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in items[n : n + size])
    print(f"{len(items)} projects in {(len(items) + size - 1) // size} batches")


def card(result: dict, rs: list[dict]) -> dict:
    t = title(rs)
    if result["status"] == "skip":
        return {"id": result["id"], "title": t, "status": "skip", "reason": result["reason"]}
    out = {
        "id": result["id"],
        "title": t,
        "status": "card",
        "gloss": result["gloss"],
        "fields": result["fields"],
        "concepts": result["concepts"],
        "acronyms": {a["acronym"]: a["expansion"] for a in result["acronyms"]},
        "queries": result["queries"],
    }
    if t is None and result.get("made_title"):
        out["made_title"] = result["made_title"]
    return out


def merge(paths: list[Path]) -> None:
    projects = {rs[0]["id"]: rs for rs in needing()}
    cards = existing()
    for path in paths:
        for result in map(json.loads, path.open()):
            cards[result["id"]] = card(result, projects[result["id"]])
    with CARDS.open("w") as f:
        f.writelines(json.dumps(c, ensure_ascii=False) + "\n" for c in sorted(cards.values(), key=lambda c: c["id"]))
    print(f"{len(cards)} in {CARDS.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--batches", type=Path, metavar="DIR")
    parser.add_argument("--size", type=int, default=20)
    parser.add_argument("--merge", nargs="+", type=Path, metavar="RESULTS")
    args = parser.parse_args()
    if args.batches:
        batches(args.batches, args.size)
    elif args.merge:
        merge(args.merge)
    else:
        need, have = needing(), existing()
        print(f"{len(need)} projects need an AY URG card; {sum(rs[0]['id'] in have for rs in need)} have one")


if __name__ == "__main__":
    main()
