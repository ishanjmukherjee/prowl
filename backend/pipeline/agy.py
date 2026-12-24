"""Run batches of records through headless Antigravity CLI (agy) agents, and record who wrote what.

A task's brief (a prompt in prompts/) and a JSON Schema for one result go to
an agent with one batch of items, each a JSON object with an "id"; the agent
answers with one result per item, in input order, which agy enforces with the
schema. Each batch is one `agy --print` call, run in an empty directory so
the agent has nothing to read but the prompt. A batch whose results are
already saved is skipped, so a run that stops can be started again.

Provenance and token use go to data/provenance.jsonl, one line per event:

- run: one agent call. task, the file its results feed (file), the ids it
  answered, model and harness, the brief and its git blob hash (so a brief
  edited later is told apart), conversation id, status, seconds, and usage
  as agy reports it: input_tokens (uncached), cache_read_tokens,
  output_tokens (thinking included) and thinking_tokens. A call made
  through headless Claude Code (pipeline.claude_code, as eval_judge makes
  them) is logged the same way, with its effort, the cache_write_tokens
  Claude Code also reports, and dollars, the list-price cost Claude Code
  gives for the call. A run whose ids would be too many to list (a screen
  of 40 projects for one topic) names the topic and gives the count as items.
- kept: which run's results went into the file, where more than one agent
  answered the same ids (two models compared, or a batch read twice): task,
  file, ids and the model whose answers were kept.
- hand: results written or changed outside an agent run, such as verdicts
  read and set by the model driving the pipeline; model and harness say who.
- quota: the harness's account quota (percent of each limit remaining, and
  when its window resets) before and after a run of batches, for estimating
  what a five-hour window holds. Claude Code's limits are logged under
  "Claude Code Five Hour Limit" and "Claude Code Weekly Limit".

Who wrote the current version of an id in a file is the last kept or hand
line that names both, or failing one, the last run that answered it. `report` sums tokens and their list-price cost by task and
model, and estimates the dollars of API use a five-hour window and a week
allow from the tokens spent between quota readings.

agy keeps its sign-in in the system keyring unless it sees an SSH session, in
which case it uses ~/.gemini/antigravity-cli's token file; a shell without a
keyring service and without SSH_CONNECTION (such as a command run through
exe.dev's exec) is refused as signed out, so SSH_CONNECTION is set here.

Usage:
  uv run python -m pipeline.agy run --task NAME --file PATH --brief prompts/X.md --schema prompts/X.schema.json --batches DIR --out DIR [--model M] [--jobs N]
  uv run python -m pipeline.agy kept --task NAME --file PATH --model M [--note TEXT] ID ...
  uv run python -m pipeline.agy hand --task NAME --file PATH --model M --harness H --note TEXT ID ...
  uv run python -m pipeline.agy report
"""

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline.records import DATA_DIR

ROOT = DATA_DIR.parent
LEDGER = DATA_DIR / "provenance.jsonl"
LOCK = threading.Lock()
MODEL = "gemini-4-neon-medium"
# List prices in dollars per million tokens: (uncached input, cached input,
# output with thinking). Gemini 4 Neon's are as third-party pricing pages
# report them (December 2026); Google's own page was not checked.
PRICES = {"gemini-4-neon": (3.00, 0.15, 15.00)}
INSTRUCTIONS = """

# Your batch

Each item below is one JSON object per line. Answer with exactly one result per item, in the same order, with the item's id. Read only what is here: there are no files to open, and no tool or search is needed. Write every result yourself.

"""


def now() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")


def log(entry: dict) -> None:
    with LOCK, LEDGER.open("a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def blob(path: Path) -> str:
    return subprocess.run(["git", "hash-object", str(path)], capture_output=True, text=True, check=True).stdout.strip()


def harness() -> str:
    out = subprocess.run(["agy", "--version"], capture_output=True, text=True, check=False).stdout.strip()
    return f"agy {out}"


def quota() -> tuple[dict, dict]:
    """agy's quota, as {"<models> <limit>": percent remaining}, and when each
    limit's window resets, where agy says."""
    out = subprocess.run(["agy", "usage"], capture_output=True, text=True, check=False, env=env()).stdout
    found = list(re.finditer(r"^(.+?)\t(.+? Limit) Remaining\t(\d+)%\t?(\S*)", out, re.MULTILINE))
    return {f"{m.group(1)} {m.group(2)}": int(m.group(3)) for m in found}, {f"{m.group(1)} {m.group(2)}": m.group(4) for m in found if m.group(4)}


def env() -> dict:
    return {**os.environ, "SSH_CONNECTION": os.environ.get("SSH_CONNECTION") or "127.0.0.1 0 127.0.0.1 22"}


def call(prompt: str, schema: dict, model: str) -> dict:
    """One agy call in an empty directory; its JSON output. The prompt goes
    as an argument, which can't hold the null bytes a few abstracts have."""
    with tempfile.TemporaryDirectory(prefix="agy-") as cwd:
        p = subprocess.run(
            ["agy", "--print", prompt.replace("\0", ""), "--model", model, "--output-format", "json", "--json-schema", json.dumps(schema)],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
            env=env(),
        )
    lines = [line for line in p.stdout.splitlines() if line.startswith("{")]
    if not lines:
        return {"status": "ERROR", "error": (p.stderr or p.stdout)[-500:], "usage": {}}
    return json.loads(lines[-1])


def run_batch(batch: Path, out: Path, args, brief: str, brief_hash: str, schema: dict, tool: str) -> str:
    items = [json.loads(line) for line in batch.open()]
    ids = [it["id"] for it in items]
    prompt = brief + INSTRUCTIONS + "\n".join(json.dumps(it, ensure_ascii=False) for it in items)
    wrapped = {"type": "object", "properties": {"results": {"type": "array", "items": schema}}, "required": ["results"]}
    for attempt in range(3):
        start = time.time()
        r = call(prompt, wrapped, args.model)
        results = (r.get("structured_output") or {}).get("results")
        got = [x.get("id") for x in results] if results else []
        ok = r.get("status") == "SUCCESS" and got == ids
        log(
            {
                "event": "run",
                "date": now(),
                "task": args.task,
                "file": args.file,
                "batch": batch.name,
                "ids": got if ok else [],
                "model": args.model,
                "harness": tool,
                "brief": args.brief,
                "brief_blob": brief_hash,
                "conversation": r.get("conversation_id"),
                "status": "ok" if ok else f"failed: {r.get('error') or 'ids differ from the batch'}"[:300],
                "seconds": round(time.time() - start, 1),
                "usage": r.get("usage", {}),
            }
        )
        if ok:
            out.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in results))
            return f"{batch.name}: {len(results)} results"
    return f"{batch.name}: FAILED"


def run(args) -> None:
    brief_path = ROOT / args.brief
    brief, schema = brief_path.read_text(), json.loads((ROOT / args.schema).read_text())
    brief_hash, tool = blob(brief_path), harness()
    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    todo = [b for b in sorted(Path(args.batches).glob("*.jsonl")) if not (outdir / b.name).exists()]
    print(f"{len(todo)} batches to run with {args.model}", flush=True)
    if not todo:
        return
    left, resets = quota()
    log({"event": "quota", "date": now(), "when": "before", "task": args.task, "quota": left, "resets": resets})
    with ThreadPoolExecutor(args.jobs) as pool:
        for msg in pool.map(lambda b: run_batch(b, outdir / b.name, args, brief, brief_hash, schema, tool), todo):
            print(msg, flush=True)
    left, resets = quota()
    log({"event": "quota", "date": now(), "when": "after", "task": args.task, "quota": left, "resets": resets})


def kept(args) -> None:
    log({"event": "kept", "date": now(), "task": args.task, "file": args.file, "ids": args.ids, "model": args.model, "note": args.note})


def hand(args) -> None:
    log({"event": "hand", "date": now(), "task": args.task, "file": args.file, "ids": args.ids, "model": args.model, "harness": args.harness, "note": args.note})


def cost(model: str, usage: dict) -> float:
    base = next((p for name, p in PRICES.items() if model.startswith(name)), None)
    if base is None:
        return 0.0
    return (usage.get("input_tokens", 0) * base[0] + usage.get("cache_read_tokens", 0) * base[1] + usage.get("output_tokens", 0) * base[2]) / 1e6


def dollars(run: dict) -> float:
    """A run's list-price cost: as its harness reported it (Claude Code does), or from PRICES."""
    return run["dollars"] if "dollars" in run else cost(run["model"], run["usage"])


def report(_args) -> None:
    entries = [json.loads(line) for line in LEDGER.open()] if LEDGER.exists() else []
    runs = [e for e in entries if e["event"] == "run"]
    totals: dict[tuple, dict] = {}
    for e in runs:
        t = totals.setdefault((e["task"], e["model"]), {"calls": 0, "failed": 0, "items": 0, "input": 0, "written": 0, "cached": 0, "output": 0, "thinking": 0, "seconds": 0.0, "dollars": 0.0})
        u = e["usage"]
        t["calls"] += 1
        t["failed"] += e["status"] != "ok"
        t["items"] += e.get("items", len(e["ids"]))
        t["input"] += u.get("input_tokens", 0)
        t["written"] += u.get("cache_write_tokens", 0)
        t["cached"] += u.get("cache_read_tokens", 0)
        t["output"] += u.get("output_tokens", 0)
        t["thinking"] += u.get("thinking_tokens", 0)
        t["seconds"] += e["seconds"]
        t["dollars"] += dollars(e)
    print("task\tmodel\tcalls\tfailed\titems\tinput\twritten\tcached\toutput\tthinking\t$\t$/item\ts/call")
    for (task, model), t in sorted(totals.items()):
        per = t["dollars"] / t["items"] if t["items"] else 0
        print(f"{task}\t{model}\t{t['calls']}\t{t['failed']}\t{t['items']}\t{t['input']}\t{t['written']}\t{t['cached']}\t{t['output']}\t{t['thinking']}\t{t['dollars']:.2f}\t{per:.4f}\t{t['seconds'] / t['calls']:.0f}")

    # What a limit's window holds: list-price dollars spent over a span of
    # runs, over the points of the limit the span used up. Runs that overlap
    # (one's quota readings inside another's) are pooled into one span.
    # Readings are whole percents, so a span that used few points says little.
    # A span in which the window reset is left out, and use of the account
    # outside these runs, as by someone working at the same time, is counted
    # as theirs.
    quotas = sorted((e for e in entries if e["event"] == "quota"), key=lambda e: e["date"])
    for key, window in (
        ("Gemini Models Five Hour Limit", "five-hour window"),
        ("Gemini Models Weekly Limit", "week"),
        ("Claude Code Five Hour Limit", "five-hour window"),
        ("Claude Code Weekly Limit", "week"),
    ):
        # Each harness's readings make their own spans: a run on one says nothing of the other's limit.
        spans, depth = [], 0
        for e in quotas:
            if key not in e["quota"]:
                continue
            if e["when"] == "before":
                if depth == 0:
                    spans.append([e, None])
                depth += 1
            elif depth:
                depth -= 1
                spans[-1][1] = e
        spent, points = 0.0, 0
        print()
        for before, after in spans:
            if after is None:
                continue
            reset = before.get("resets", {}).get(key), after.get("resets", {}).get(key)
            if all(reset) and reset[0] != reset[1]:
                continue
            used = before["quota"][key] - after["quota"][key]
            took = sum(dollars(e) for e in runs if before["date"] <= e["date"] <= after["date"] and e["harness"].startswith("agy" if key.startswith("Gemini") else "claude-code") and (e["model"].startswith("gemini") or not key.startswith("Gemini")))
            print(f"{key}, {before['date']} to {after['date']}: ${took:.2f} took {used} points")
            spent += took
            points += max(used, 0)
        if points:
            print(f"{window}: ${spent:.2f} of list-price use took {points} points, so about ${spent / points * 100:.0f} a {window}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--task", required=True)
    r.add_argument("--file", required=True, help="the repository file the results feed")
    r.add_argument("--brief", required=True, help="the brief, relative to the repository root")
    r.add_argument("--schema", required=True, help="JSON Schema of one result, relative to the repository root")
    r.add_argument("--batches", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--model", default=MODEL)
    r.add_argument("--jobs", type=int, default=4)
    k = sub.add_parser("kept")
    k.add_argument("--task", required=True)
    k.add_argument("--file", required=True)
    k.add_argument("--model", required=True)
    k.add_argument("--note", default="")
    k.add_argument("ids", nargs="+")
    h = sub.add_parser("hand")
    h.add_argument("--task", required=True)
    h.add_argument("--file", required=True)
    h.add_argument("--model", required=True)
    h.add_argument("--harness", required=True)
    h.add_argument("--note", required=True)
    h.add_argument("ids", nargs="+")
    sub.add_parser("report")
    args = parser.parse_args()
    {"run": run, "kept": kept, "hand": hand, "report": report}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
