"""The skills each project shows, for searches by what a student did.

A professor hiring a research assistant and a student after past projects
that used a method both search for how the work was done. A card says what a
project is about and leaves its procedure out, so such searches found few of
the projects they were after, and called most of those weaker matches. So a
model reads each project that has an abstract and lists what the student who
did it has shown they can do (prompts/skills.md), skills the work plainly
required among them. Search reads the list and never shows it, as with a card.

A project with only a title gets no list: lists tried on 92 such titles were
mostly guesses from the field.

data/generated/skills.jsonl holds one line per project read:

- id: the project's id (its head record's). pipeline.projects gives the
  project its line's skills by it.
- key: a hash of the text the skills were read from (see text).
- skills: 3 to 8 short phrases, or none if the text shows no skill.
- model: which model read it.

A project is pending when it has an abstract and no line, or its text no
longer has its line's key. A changed project keeps its old skills until it is
read again. data/overrides.jsonl patches lines by id like any generated
file's.

The pending projects are read in batches of BATCH by READER through headless
Claude Code (pipeline.claude_code). Its safety filter declines a few batches
of biology abstracts, which FALLBACK reads. Each call is logged to
data/provenance.jsonl, and each batch's lines are written as it is read, so a
run that stops carries on where it left off. After a run, embed the new
skills with pipeline.embed.

Usage: uv run python -m pipeline.skills [--jobs 8] [--limit N] [--check]
--limit reads only the first N pending projects, to try a change of brief;
--check only counts the pending, and exits 1 if there are any.
"""

import argparse
import hashlib
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from pipeline import agy, claude_code
from pipeline.projects import DATA_DIR, SKILLS, load_projects

BRIEF = "prompts/skills.md"
SCHEMA = "prompts/skills.schema.json"
READER = "claude-haiku-5-5"
FALLBACK = "claude-sonnet-5-5"
EFFORT = "medium"
BATCH = 12
REFUSAL = re.compile(r"can't help with this|/legal/aup", re.IGNORECASE)


def text(p: dict) -> str | None:
    """What the reader is given of a project: its title, its records' sources
    and years, and the longest of its abstracts and a fellowship's
    descriptions, whole. None for a project without any."""
    bodies = [e["abstract"] for e in p["entries"]] + [t for r in p["records"] for t in (r.get("abstract"), (r.get("extra") or {}).get("description"))]
    body = " ".join(max(filter(None, bodies), key=len, default="").split())
    if not body:
        return None
    sources = sorted({f"{r['source']} {r['year']}" for r in p["records"]})
    return f"Title: {p['title'] or p['made_title'] or 'Untitled'}\nSources: {', '.join(sources)}\nAbstract: {body}"


def key(shown: str) -> str:
    return hashlib.sha256(shown.encode()).hexdigest()[:10]


def load() -> dict[str, dict]:
    path = DATA_DIR / SKILLS
    return {x["id"]: x for x in map(json.loads, path.open())} if path.exists() else {}


def save(table: dict[str, dict], order: list[str]) -> None:
    """The lines of the projects there still are, in the projects' order."""
    (DATA_DIR / SKILLS).write_text("".join(json.dumps(table[id], ensure_ascii=False) + "\n" for id in order if id in table))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    projects = load_projects()
    texts = {p["id"]: t for p in projects if (t := text(p))}
    table = {id: line for id, line in load().items() if id in texts}
    pending = [id for id, t in texts.items() if id not in table or table[id]["key"] != key(t)]
    print(f"{len(texts)} projects with an abstract, {len(pending)} of them pending", flush=True)
    if args.check:
        return 1 if pending else 0
    pending = pending[: args.limit]

    brief = (agy.ROOT / BRIEF).read_text()
    schema = json.loads((agy.ROOT / SCHEMA).read_text())
    blob, harness = agy.blob(agy.ROOT / BRIEF), claude_code.harness()
    lock = threading.Lock()

    def ask(ids: list[str], model: str) -> dict:
        """One call, logged; its answer has skills by project id when it
        covers the batch."""
        prompt = brief.strip() + "\n\n" + "\n\n".join(f"{n}. {texts[id]}" for n, id in enumerate(ids, 1))
        start = time.time()
        r = claude_code.call(prompt, schema, model, EFFORT)
        answer = (r.get("structured_output") or {}).get("projects", [])
        ok = r["status"] == "SUCCESS" and sorted(x["n"] for x in answer) == list(range(1, len(ids) + 1))
        agy.log({
            "event": "run",
            "date": agy.now(),
            "task": "skills",
            "file": f"data/{SKILLS}",
            "batch": key(" ".join(ids)),
            "ids": ids if ok else [],
            "items": len(ids) if ok else 0,
            "model": model,
            "harness": harness,
            "brief": BRIEF,
            "brief_blob": blob,
            "conversation": r.get("conversation_id"),
            "status": "ok" if ok else f"failed: {r.get('error') or 'the answer does not cover the batch'}"[:300],
            "seconds": round(time.time() - start, 1),
            "usage": r.get("usage", {}),
            "effort": EFFORT,
            "dollars": r.get("dollars"),
        })
        return {**r, "skills": {ids[x["n"] - 1]: x["skills"] for x in answer} if ok else None}

    def one(ids: list[str]) -> bool:
        model, tries = READER, 0
        while tries < 3:
            r = ask(ids, model)
            if r["skills"] is not None:
                with lock:
                    table.update({id: {"id": id, "key": key(texts[id]), "skills": skills, "model": model} for id, skills in r["skills"].items()})
                    save(table, list(texts))
                return True
            if r["status"] == "LIMIT":
                return False
            if model == READER and REFUSAL.search(str(r.get("error"))):
                model = FALLBACK
            else:
                tries += 1
        return False

    batches = [pending[i : i + BATCH] for i in range(0, len(pending), BATCH)]
    with ThreadPoolExecutor(args.jobs) as pool:
        left = [b for b, done in zip(batches, pool.map(one, batches)) if not done]
    print(f"read {sum(map(len, batches)) - sum(map(len, left))} projects" + (f"; {len(left)} batches failed, run again to retry them" if left else ""))
    return 1 if left else 0


if __name__ == "__main__":
    raise SystemExit(main())
