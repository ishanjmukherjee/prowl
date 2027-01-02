"""Relevance judgments for the ranking eval: which projects answer each topic's search.

data/eval/topics.jsonl holds the topics, one searcher each:

- id, and intent: what the searcher is after, which decides how eval_rank
  scores the topic ("advisor", "prior work", "curiosity", "method",
  "constraint", "teaching", an instructor after examples to show a class,
  "story", a journalist after one to tell, "combination", a student after
  projects that join two of their interests, "resource", one after projects
  that used a given dataset, instrument or collection, or "hiring"). The
  topics of APART's intents are scored beside the rest and left out of the
  means and sweeps over them.
- need: what they want, in a few sentences that also say what is only
  marginal. Judges read this and nothing else of the topic.
- queries: the same need typed several ways, by form: "keywords", a plain
  "question", "intent" (with words such as "professors who" or "projects
  on" that say what kind of result is wanted) and, for some, a "typo".

The collection is small enough to read whole, so each topic is judged
against every project and not only against what some ranking returned: a
pool of rankings' top results leaves unjudged whatever a new ranking finds,
and scores it as wrong. The reading is in two passes.

screen: a small model (SCREENER) reads every project for a topic, in batches
of SCREEN_BATCH, under prompts/eval_screen.md, and keeps any that might be
relevant. It sees a project's title, sources and abstract, cut where the
judges' is (SCREEN_TEXT), or for a project without one its card's gloss.
data/eval/screen.jsonl holds one line a topic: {topic, need, through, text,
kept}. A project the screen leaves out has grade 0.

grade: JUDGES, two models of different families, grade projects 0 to 3 under
prompts/eval_grade.md, in batches of GRADE_BATCH. A judge sees what a result
shows (the title, sources, advisors and abstract, cut at ABSTRACT characters)
and never the card, which is what the ranking reads. data/eval/grades.jsonl
holds one line a grade: {topic, need, project, key, judge, grade}.

- The first judge grades every project the screen kept, and the top POOL of
  the hybrid, BM25 and dense rankings for each of the topic's queries.
- The second grades those the first gave 2 or more, and CONFIRM of its 0s
  and 1s, picked by a hash of the topic and project. A project needs a 2
  from both to count, so a second grade cannot change what a 0 or 1 from the
  first already settled; the sample is graded to measure how far the judges
  agree. The second graded every 1 of the first 60 topics and some of the
  hiring topics.

Claude's safety filter declines a few batches of biology abstracts whatever
is asked of them. Such a batch is not asked again. A screen batch goes to
SCREEN_FALLBACK instead; a grade batch is left with the other judge's grades
alone, and a line with no grade records that the judge declined.

A project answers a topic (relevant) when every judge that graded it gave 2
or 3; its gain, for measures that weigh results, is the judges' mean of
grade - 1, floored at 0. So a 1, "marginal", counts for nothing, which is
also where judges disagree most.

What was read is recorded, so that a change costs only its own reading:

- data/eval/corpus.jsonl lists each project as the judges saw it: {id, key,
  since}. key is a hash of what a result shows of it, whatever the order
  (see shown), and since counts the runs that found the corpus changed. A
  project that is new, or shows something new, gets the next number.
- A topic's through is the last since its screen has read, so after a source
  is added only the new and changed projects are screened. A grade stands
  while its project still has its key.
- A topic's text is how many characters of each abstract its screen read (a
  line without it, FIRST_TEXT). When SCREEN_TEXT is longer, the projects that
  were cut short and not kept are screened again; what was kept stands.
- need is a hash of the topic's need. A topic whose need is rewritten is
  screened and graded again from nothing; its queries can change freely.

Each batch is one call to headless Claude Code (pipeline.claude_code) or
Antigravity (pipeline.agy), logged to data/provenance.jsonl with its tokens
and what it would cost at list prices. A run stops before a harness's
five-hour limit has less than its FLOOR percent left or its weekly limit
less than WEEK_FLOOR, or when the limit refuses a call, and exits 3; what it has read is kept (finished screen
batches in data/eval/work/, which git ignores), so the same command carries
on after the limit resets.

The judges are models, and models call more projects relevant than people
do, and agree with each other more than with people. label is for checking
them against a person: it shows a need and a project as the judges saw
them, without their grades, and takes a grade from the keyboard into
data/eval/human.jsonl ({topic, need, project, key, grade}). It draws most
from where a person's grade says most (LABEL_SHARES): projects the judges
split on and projects they call relevant. agreement prints how far the
judges agree with each other and with the person, as Cohen's kappa on
relevant or not.

Usage: uv run python -m eval_judge screen [--topic ID ...] [--jobs 8]
       uv run python -m eval_judge grade [--judge NAME ...] [--topic ID ...] [--jobs 4] [--no-pool]
       uv run python -m eval_judge status
       uv run python -m eval_judge label [-n 100]
       uv run python -m eval_judge agreement
"""

import argparse
import contextlib
import fcntl
import hashlib
import json
import re
import shutil
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from pipeline import agy, claude_code
from pipeline.records import DATA_DIR

EVAL = DATA_DIR / "eval"
TOPICS = EVAL / "topics.jsonl"
CORPUS = EVAL / "corpus.jsonl"
SCREEN = EVAL / "screen.jsonl"
GRADES = EVAL / "grades.jsonl"
HUMAN = EVAL / "human.jsonl"
WORK = EVAL / "work"
SCREEN_BRIEF = "prompts/eval_screen.md"
GRADE_BRIEF = "prompts/eval_grade.md"

SCREEN_BATCH = 40
GRADE_BATCH = 20
# As deep as eval_rank scores, so that no result it counts was left to the screen alone.
POOL = 50
ABSTRACT = 1500
# Methods are often named late in an abstract, past where a shorter cut ends.
SCREEN_TEXT = ABSTRACT
FIRST_TEXT = 350
# (harness, model, effort). agy names the effort in the model.
SCREENER = ("claude", "claude-haiku-5-5", "medium")
# The first judge grades everything; see CONFIRM for what the others grade.
JUDGES = {"claude": ("claude", "claude-opus-5-5", "medium"), "gemini": ("agy", "gemini-4-neon-medium", None)}
FIRST = next(iter(JUDGES))
# The share of the first judge's 0s and 1s that the other judges also grade.
CONFIRM = 0.1
# Percent of each harness's five-hour limit a run leaves unused. MARGIN is
# taken off before that for the calls in flight when the reading comes in.
FLOOR = {"claude": 20, "agy": 0}
MARGIN = 2
# A week's limit locks an account out for days, so a run also stops short of it.
WEEK_FLOOR = 10
AGY_FIVE_HOUR = "Gemini Models Five Hour Limit"
RELEVANT = 2
APART = ("hiring",)
# The share of a labelling session drawn from each of strata()'s kinds of project.
LABEL_SHARES = {"split": 0.3, "relevant": 0.4, "marginal": 0.2, "zero": 0.1}
# A model's safety filter declining a batch, as Claude Code words it. Some
# batches of biology abstracts are declined whatever is asked of them.
REFUSAL = re.compile(r"can't help with this|/legal/aup", re.IGNORECASE)
REFUSED = "refused"
# Who screens a batch the screener's filter declines.
SCREEN_FALLBACK = ("claude", "claude-sonnet-5-5", "medium")


def short(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:10]


def topics(only: list[str] | None = None) -> list[dict]:
    rows = [json.loads(line) for line in TOPICS.open()]
    for t in rows:
        t["need_key"] = short(t["need"])
    if only:
        if unknown := set(only) - {t["id"] for t in rows}:
            raise SystemExit(f"no such topic: {', '.join(sorted(unknown))}")
        rows = [t for t in rows if t["id"] in only]
    return rows


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open()] if path.exists() else []


def save(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def shown(projects: list[dict]) -> dict[str, dict]:
    """Each of a corpus's projects as the readers see it: {screen, length, judge, key, abstract}.
    judge is what a result shows; screen is a line of it, with the card's
    gloss standing in for an abstract the project lacks, and length how long
    that text is uncut; abstract says whether it has one. key is a hash of the titles, sources, advisors and
    abstract that judge gives, whichever title leads and in whatever order
    the advisors come, so a project keeps its key when only the order of
    its records changes. The advisors are as the records print them, so that it
    keeps it too when a result names one otherwise (see called)."""
    from called import listings
    from search import TAGS, advisor_name, public

    out = {}
    for p in projects:
        r = public(p)
        title = r["title"] or (f"Untitled project: {r['made_title']}" if r["made_title"] else "Untitled project")
        bodies, others = [], []
        advisors = [advisor_name(a) for x in listings(p) for a in x["advisor"]]
        for x in r["records"]:
            bodies += [x[k] for k in ("abstract", "description") if x.get(k)]
            others += [x["title"]] if x.get("title") else []
            for e in x.get("listings", []):
                bodies += [e["abstract"]] if e["abstract"] else []
                others += [e["title"]] if e["title"] else []
        others = [t for t in dict.fromkeys(others) if t != r["title"]]
        body = " ".join(max(bodies, key=len).split()) if bodies else ""
        gloss = next((c["card"]["gloss"] for c in p["cards"] if c["card"].get("gloss")), "")
        tags = ", ".join(sorted({f"{TAGS[x['source']]} {x['year']}" for x in r["records"]}))
        judge = f"Title: {title}\n"
        if others:
            judge += f"Also titled: {'; '.join(others)[:400]}\n"
        judge += f"Sources: {tags}\n"
        if advisors:
            judge += f"Advisor: {', '.join(dict.fromkeys(advisors))[:300]}\n"
        judge += f"Abstract: {body[:ABSTRACT]}" if body else "(No abstract. The result shows only the title.)"
        key = short(json.dumps([sorted({title, *others}), tags, sorted(set(advisors)), body[:ABSTRACT]], ensure_ascii=False))
        out[p["id"]] = {"screen": f"{title} ({tags}). {(body or gloss)[:SCREEN_TEXT]}", "length": len(body or gloss), "judge": judge, "key": key, "abstract": bool(body)}
    return out


def sync(texts: dict[str, dict]) -> list[dict]:
    """data/eval/corpus.jsonl brought up to the projects as they are now: a
    project that is new or shows something new takes the next since."""
    old = {r["id"]: r for r in load(CORPUS)}
    latest = max((r["since"] for r in old.values()), default=0)
    rows = [old[id] if id in old and old[id]["key"] == t["key"] else {"id": id, "key": t["key"], "since": latest + 1} for id, t in sorted(texts.items())]
    if rows != [old[id] for id in sorted(old)]:
        save(CORPUS, rows)
        print(f"corpus: {sum(r['since'] > latest for r in rows)} projects new or changed, {len(set(old) - set(texts))} gone", flush=True)
    return rows


def rankings(index, query: str, n: int) -> dict[str, list[str]]:
    """The top n project ids for a query under each ranking: the site's own
    ("hybrid") and its two halves alone. The site's is its whole ranking,
    weaker matches where they rank and not after where its results end."""
    from search import Mode

    ids = [p["id"] for p in index.corpus.projects]
    found = index.scores(query)
    bm25, dense = found.bm25, found.dense
    return {
        "hybrid": [p["id"] for p in index.search(query, n=n, mode=Mode.RANKING).results],
        "bm25": [ids[i] for i in np.argsort(-bm25, kind="stable")[:n] if bm25[i] > 0],
        "dense": [ids[i] for i in np.argsort(-dense, kind="stable")[:n] if dense[i] > -np.inf],
    }


@contextlib.contextmanager
def grades_locked():
    """Hold data/eval/grades.jsonl against another run's writes: two judges
    can grade at once, each in its own process."""
    WORK.mkdir(parents=True, exist_ok=True)
    with (WORK / "grades.lock").open("w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


class Halt(Exception):
    pass


class Reader:
    """A model on a harness, its calls logged, that stops at its limit."""

    def __init__(self, spec: tuple, task: str, file: Path, brief: str) -> None:
        self.harness, self.model, self.effort = spec
        self.task, self.file, self.brief = task, str(file.relative_to(agy.ROOT)), brief
        self.text = (agy.ROOT / brief).read_text()
        self.blob = agy.blob(agy.ROOT / brief)
        self.tool = claude_code.harness() if self.harness == "claude" else agy.harness()
        self.halted: str | None = None
        self.calls = 0
        self.lock = threading.Lock()

    def quota(self, when: str) -> None:
        """Log the harness's quota, and halt if its five-hour limit is at the floor."""
        if self.harness == "claude":
            r = claude_code.call("Answer with the word ok.", {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}, "claude-haiku-5-5", "low")
            left, resets = r.get("quota", {}), r.get("resets", {})
            if r["status"] == "LIMIT":
                self.halted = f"Claude Code's limit refused the call; it resets {resets.get(claude_code.FIVE_HOUR, 'later')}"
        else:
            left, resets = agy.quota()
        agy.log({"event": "quota", "date": agy.now(), "when": when, "task": self.task, "quota": left, "resets": resets})
        self.check(left, resets)

    def check(self, left: dict, resets: dict) -> None:
        key = claude_code.FIVE_HOUR if self.harness == "claude" else AGY_FIVE_HOUR
        week = key.replace("Five Hour", "Weekly")
        for name, floor in ((key, FLOOR[self.harness] + MARGIN), (week, WEEK_FLOOR)):
            if name in left and left[name] <= floor and not self.halted:
                self.halted = f"{name} has {left[name]}% left (a run stops at {floor}%); it resets {resets.get(name, 'later')}"

    def call(self, prompt: str, schema: dict, batch: str, ids: list[str], items: int, valid) -> dict | None:
        """The answer to one batch; None if it failed three times; or REFUSED
        if the model's safety filter declined the batch, which is not asked
        again. valid says whether an answer covers the batch. Raises Halt at
        the limit."""
        for _ in range(3):
            if self.halted:
                raise Halt(self.halted)
            start = time.time()
            r = claude_code.call(prompt, schema, self.model, self.effort) if self.harness == "claude" else agy.call(prompt, schema, self.model)
            answer = r.get("structured_output")
            ok = r.get("status") == "SUCCESS" and answer is not None and valid(answer)
            limit = r.get("status") == "LIMIT" or (self.harness == "agy" and not ok and re.search(r"quota|rate.?limit|exhausted|\b429\b", str(r.get("error")), re.IGNORECASE))
            entry = {
                "event": "run",
                "date": agy.now(),
                "task": self.task,
                "file": self.file,
                "batch": batch,
                "ids": ids if ok else [],
                "items": items if ok else 0,
                "model": self.model,
                "harness": self.tool,
                "brief": self.brief,
                "brief_blob": self.blob,
                "conversation": r.get("conversation_id"),
                "status": "ok" if ok else f"failed: {r.get('error') or 'the answer does not cover the batch'}"[:300],
                "seconds": round(time.time() - start, 1),
                "usage": r.get("usage", {}),
            }
            if self.effort:
                entry["effort"] = self.effort
            if "dollars" in r:
                entry["dollars"] = r["dollars"]
            agy.log(entry)
            if limit:
                self.halted = f"{self.tool}'s limit refused a call: {str(r.get('error'))[:120]}"
                raise Halt(self.halted)
            if not ok and REFUSAL.search(str(r.get("error"))):
                return REFUSED
            if self.harness == "claude":
                self.check(r.get("quota", {}), r.get("resets", {}))
            else:
                with self.lock:
                    self.calls += 1
                    due = self.calls % 10 == 0
                if due:
                    self.check(*agy.quota())
            if ok:
                return answer
        return None


def screen_prompt(brief: str, topic: dict, lines: list[str]) -> str:
    listing = "\n".join(f"[{n}] {line}" for n, line in enumerate(lines, 1))
    return f"{brief}\n\n# The searcher\n\n{topic['need']}\n\n# Your batch\n\n{len(lines)} projects, numbered 1 to {len(lines)}.\n\n{listing}\n"


def grade_prompt(brief: str, topic: dict, blocks: list[str]) -> str:
    listing = "\n\n".join(f"[{n}]\n{block}" for n, block in enumerate(blocks, 1))
    return f"{brief}\n\n# The searcher\n\n{topic['need']}\n\n# Your batch\n\n{len(blocks)} projects, numbered 1 to {len(blocks)}.\n\n{listing}\n"


def run(reader: Reader, jobs: int, work: list, one) -> int:
    """one(item) for every item of work, jobs at a time, until done or the
    reader halts; the exit code."""
    reader.quota("before")
    failed, halted = 0, reader.halted
    if not halted:
        def guarded(item):
            try:
                return one(item)
            except Halt as e:
                return e
            except Exception as e:
                # One batch that can't be sent must not end the run for the rest.
                print(f"a batch failed: {type(e).__name__}: {e}", flush=True)
                return False

        with ThreadPoolExecutor(jobs) as pool:
            for done in pool.map(guarded, work):
                failed += done is False
                if isinstance(done, Halt):
                    halted = halted or str(done)
        reader.quota("after")
    if failed:
        print(f"{failed} batches failed three times; run again to retry them", flush=True)
    if halted:
        print(f"stopped: {halted}", flush=True)
        return 3
    return 1 if failed else 0


def screen(args) -> int:
    from corpus import load as load_corpus

    texts = shown(load_corpus().projects)
    corpus = sync(texts)
    latest = max(r["since"] for r in corpus)
    done = {r["topic"]: r for r in load(SCREEN)}
    schema = json.loads((agy.ROOT / "prompts/eval_screen.schema.json").read_text())
    reader = Reader(SCREENER, "eval-screen", SCREEN, SCREEN_BRIEF)
    fallback = Reader(SCREEN_FALLBACK, "eval-screen", SCREEN, SCREEN_BRIEF)
    lock = threading.Lock()
    # The batches the screener's filter declined, by their projects: the same
    # batch is declined for every topic, so later topics don't ask again.
    refused_path = WORK / "screen" / "refused.json"
    refused = set(json.loads(refused_path.read_text())) if refused_path.exists() else set()

    # A topic's batches: the projects its screen has not read, or not as far
    # as it now reads, in corpus order.
    work = []
    for t in topics(args.topic):
        was = done.get(t["id"])
        through = was["through"] if was and was["need"] == t["need_key"] else 0
        cut, kept = (was.get("text", FIRST_TEXT), set(was["kept"])) if through else (SCREEN_TEXT, set())
        rows = [r for r in corpus if r["since"] > through or (cut < SCREEN_TEXT and texts[r["id"]]["length"] > cut and r["id"] not in kept)]
        if not rows:
            continue
        t["was"] = was if through else None
        t["batches"] = [rows[i : i + SCREEN_BATCH] for i in range(0, len(rows), SCREEN_BATCH)]
        t["left"] = len(t["batches"])
        t["dir"] = WORK / "screen" / f"{t['id']}-{t['need_key']}-{SCREEN_TEXT}"
        t["dir"].mkdir(parents=True, exist_ok=True)
        work += [(t, b) for b in t["batches"]]
    print(f"{len(work)} batches to screen with {reader.model}", flush=True)
    if not work:
        return 0

    def path(t: dict, batch: list[dict]) -> Path:
        return t["dir"] / f"{short(' '.join(r['id'] + r['key'] for r in batch))}.json"

    def finish(t: dict) -> None:
        read = {r["id"] for b in t["batches"] for r in b}
        kept = {id for b in t["batches"] for id in json.loads(path(t, b).read_text())}
        # What an earlier screen kept stands, but for projects read again or gone.
        if t["was"]:
            kept |= {id for id in t["was"]["kept"] if id not in read and id in texts}
        done[t["id"]] = {"topic": t["id"], "need": t["need_key"], "through": latest, "text": SCREEN_TEXT, "model": reader.model, "kept": sorted(kept)}
        save(SCREEN, [done[k] for k in sorted(done)])
        shutil.rmtree(t["dir"])
        print(f"{t['id']}: kept {len(kept)} of {len(read)} read", flush=True)

    def one(item) -> bool:
        t, batch = item
        out = path(t, batch)
        if not out.exists():
            prompt = screen_prompt(reader.text, t, [texts[r["id"]]["screen"] for r in batch])
            call = (prompt, schema, f"{t['id']}/{out.stem}", [t["id"]], len(batch), lambda a: all(isinstance(n, int) and 1 <= n <= len(batch) for n in a.get("relevant", [None])))
            answer = REFUSED if out.stem in refused else reader.call(*call)
            if answer == REFUSED:
                with lock:
                    refused.add(out.stem)
                    refused_path.write_text(json.dumps(sorted(refused)))
                answer = fallback.call(*call)
            if answer is None or answer == REFUSED:
                return False
            out.write_text(json.dumps(sorted({batch[n - 1]["id"] for n in answer["relevant"]})))
        with lock:
            t["left"] -= 1
            if not t["left"]:
                finish(t)
        return True

    return run(reader, args.jobs, work, one)


def grades(corpus: list[dict] | None = None, declined: bool = False) -> dict[str, dict[str, dict[str, int]]]:
    """topic -> project -> judge -> grade, for the grades that still stand:
    of a topic's current need, a project as it now shows, and a judge in
    JUDGES. A judge whose safety filter declined a project's batch has a
    line with no grade, which is left out unless declined is set."""
    keys = {r["id"]: r["key"] for r in corpus or load(CORPUS)}
    needs = {t["id"]: t["need_key"] for t in topics()}
    out: dict = defaultdict(lambda: defaultdict(dict))
    for g in load(GRADES):
        if needs.get(g["topic"]) == g["need"] and keys.get(g["project"]) == g["key"] and g["judge"] in JUDGES and (declined or g["grade"] is not None):
            out[g["topic"]][g["project"]][g["judge"]] = g["grade"]
    return out


def relevant(by_judge: dict[str, int]) -> bool:
    return bool(by_judge) and min(by_judge.values()) >= RELEVANT


def awaited(topic: str, project: str, given: dict) -> bool:
    """Whether some judge is still to grade a project, given its lines (declined ones included)."""
    return any(j not in given and confirms(j, topic, project, given) for j in JUDGES)


def gain(by_judge: dict[str, int]) -> float:
    return sum(max(g - 1, 0) for g in by_judge.values()) / len(by_judge) if by_judge else 0.0


def confirms(judge: str, topic: str, project: str, given: dict) -> bool:
    """Whether judge is to grade a project, given the grades it has: the first
    judge grades all; another grades what the first gave RELEVANT or more or
    declined, and CONFIRM of the rest."""
    if judge == FIRST:
        return True
    if FIRST not in given:
        return False
    first = given[FIRST]
    return first is None or first >= RELEVANT or int(short(f"{topic} {project}"), 16) % 1000 < CONFIRM * 1000


def grade(args) -> int:
    import eval_index

    index = eval_index.load()
    texts = shown(index.corpus.projects)
    corpus = sync(texts)
    keys = {r["id"]: r["key"] for r in corpus}
    screened = {r["topic"]: r for r in load(SCREEN)}
    latest = max(r["since"] for r in corpus)
    schema = json.loads((agy.ROOT / "prompts/eval_grade.schema.json").read_text())
    lock = threading.Lock()
    code = 0
    wanted = topics(args.topic)
    unscreened = [t["id"] for t in topics() if (s := screened.get(t["id"])) is None or s["need"] != t["need_key"] or s["through"] < latest]
    pending = [t["id"] for t in wanted if t["id"] in unscreened]
    if pending:
        print(f"not screened, or not through the whole corpus, so left out: {' '.join(pending)}", flush=True)
    wanted = [t for t in wanted if t["id"] not in pending]
    if not args.no_pool:
        eval_index.prepare(index, (q for t in wanted for q in t["queries"].values()))
    pools = {t["id"]: {id for q in t["queries"].values() for ranked in rankings(index, q, POOL).values() for id in ranked} if not args.no_pool else set() for t in wanted}

    for name in args.judge or list(JUDGES):
        have = grades(corpus, declined=True)
        reader = Reader(JUDGES[name], "eval-grade", GRADES, GRADE_BRIEF)
        work = []
        for t in wanted:
            todo = sorted(id for id in set(screened[t["id"]]["kept"]) | pools[t["id"]] if name not in have[t["id"]].get(id, {}) and confirms(name, t["id"], id, have[t["id"]].get(id, {})))
            work += [(t, todo[i : i + GRADE_BATCH]) for i in range(0, len(todo), GRADE_BATCH)]
        print(f"{name}: {len(work)} batches to grade with {reader.model}", flush=True)
        if not work:
            continue

        def one(item, name=name, reader=reader) -> bool:
            t, batch = item
            prompt = grade_prompt(reader.text, t, [texts[id]["judge"] for id in batch])
            answer = reader.call(
                prompt, schema, f"{t['id']}/{short(' '.join(batch))}", [f"{t['id']}|{id}" for id in batch], len(batch),
                lambda a: sorted(x.get("n") for x in a.get("grades", [])) == list(range(1, len(batch) + 1)) and all(x.get("grade") in (0, 1, 2, 3) for x in a["grades"]),
            )
            if answer is None:
                return False
            if answer == REFUSED:
                answer = {"grades": [{"n": n, "grade": None} for n in range(1, len(batch) + 1)]}
                print(f"{name} declined a batch of {len(batch)} for {t['id']}; they keep the other judge's grade alone", flush=True)
            rows = [{"topic": t["id"], "need": t["need_key"], "project": batch[x["n"] - 1], "key": keys[batch[x["n"] - 1]], "judge": name, "grade": x["grade"]} for x in answer["grades"]]
            with lock, grades_locked(), GRADES.open("a") as f:
                f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            return True

        code = max(code, run(reader, args.jobs, work, one))
    # One line a grade, the last given standing, in a fixed order.
    with grades_locked():
        last = {(g["topic"], g["project"], g["judge"], g["need"], g["key"]): g for g in load(GRADES)}
        save(GRADES, [last[k] for k in sorted(last)])
    return code


def kappa(pairs: list[tuple[int, int]]) -> float:
    """Cohen's kappa between two readers on whether a project is relevant (a grade of RELEVANT or more)."""
    a, b = [x >= RELEVANT for x, _ in pairs], [y >= RELEVANT for _, y in pairs]
    n = len(pairs)
    observed = sum(x == y for x, y in zip(a, b)) / n
    chance = sum(a) * sum(b) / n**2 + (n - sum(a)) * (n - sum(b)) / n**2
    return (observed - chance) / (1 - chance) if chance < 1 else 1.0


def strata(have: dict) -> dict[str, list[tuple[str, str]]]:
    """The graded (topic, project) pairs by how the judges left them: "split"
    (one judge says relevant, another not), "relevant", "marginal" (at most a
    1) and "zero", each in an order fixed by a hash."""
    out = defaultdict(list)
    for topic, projects in have.items():
        for project, x in projects.items():
            said = {g >= RELEVANT for g in x.values()}
            out["split" if len(said) > 1 else "relevant" if said == {True} else "marginal" if max(x.values()) else "zero"].append((topic, project))
    return {k: sorted(v, key=lambda pair: short(" ".join(pair))) for k, v in out.items()}


def label(args) -> int:
    from corpus import load as load_corpus

    texts = shown(load_corpus().projects)
    corpus = sync(texts)
    keys = {r["id"]: r["key"] for r in corpus}
    by_id = {t["id"]: t for t in topics()}
    done = {(r["topic"], r["project"]) for r in load(HUMAN) if by_id.get(r["topic"], {}).get("need_key") == r["need"] and keys.get(r["project"]) == r["key"]}
    by_stratum = strata(grades(corpus))
    # Most of a session goes where a person's grade says most: where the judges split, then what they call relevant.
    queue = [pair for name, share in LABEL_SHARES.items() for pair in by_stratum.get(name, [])[: round(args.n * share)]]
    queue = sorted((pair for pair in queue if pair not in done), key=lambda pair: short(" ".join(pair)))
    print(f"{len(queue)} to grade. Type 0, 1, 2 or 3 and Enter; s skips one, q stops. The judges' grades are not shown.\n")
    for n, (topic, project) in enumerate(queue, 1):
        print(f"[{n}/{len(queue)}] What they want: {by_id[topic]['need']}\n\n{texts[project]['judge']}\n")
        while (answer := input("grade: ").strip()) not in ("0", "1", "2", "3", "s", "q"):
            pass
        if answer == "q":
            break
        if answer != "s":
            with HUMAN.open("a") as f:
                f.write(json.dumps({"topic": topic, "need": by_id[topic]["need_key"], "project": project, "key": keys[project], "grade": int(answer)}) + "\n")
        print()
    return 0


def agreement(_args) -> int:
    corpus = load(CORPUS)
    keys = {r["id"]: r["key"] for r in corpus}
    needs = {t["id"]: t["need_key"] for t in topics()}
    have = grades(corpus)
    names = list(JUDGES)

    def line(label: str, pairs: list[tuple[int, int]]) -> None:
        if len(pairs) < 2:
            print(f"{label}: {len(pairs)} projects graded by both, too few to say")
            return
        table = Counter((x >= RELEVANT, y >= RELEVANT) for x, y in pairs)
        print(f"{label}: {len(pairs)} projects, kappa {kappa(pairs):.2f}; relevant to both {table[True, True]}, to the first alone {table[True, False]}, to the second alone {table[False, True]}, to neither {table[False, False]}")

    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            line(f"{a} and {b}", [(x[a], x[b]) for g in have.values() for x in g.values() if a in x and b in x])
    print(f"(a judge after the first grades only what the first gave {RELEVANT} or more, and {CONFIRM:.0%} of the rest; on the first topics, every 1 too)")
    human = {(r["topic"], r["project"]): r["grade"] for r in load(HUMAN) if needs.get(r["topic"]) == r["need"] and keys.get(r["project"]) == r["key"]}
    if not human:
        print("no human grades yet; run eval_judge label")
        return 0
    for name in names:
        line(f"human and {name}", [(g, have[t][p][name]) for (t, p), g in human.items() if name in have[t].get(p, {})])
    line("human and the judges together", [(g, RELEVANT if relevant(have[t][p]) else 0) for (t, p), g in human.items() if have[t].get(p)])
    return 0


def status(_args) -> int:
    corpus = load(CORPUS)
    latest = max((r["since"] for r in corpus), default=0)
    screened = {r["topic"]: r for r in load(SCREEN)}
    have, full = grades(corpus), grades(corpus, declined=True)
    print(f"{len(corpus)} projects in the corpus as judged")
    print(f"{'topic':6} {'intent':11} {'kept':>5} {'graded':>7} " + " ".join(f"{j:>7}" for j in JUDGES) + f" {'relevant':>8}  query")
    counts = Counter()
    for t in topics():
        s = screened.get(t["id"])
        whole = s is not None and s["through"] == latest and s.get("text", FIRST_TEXT) >= SCREEN_TEXT
        state = "-" if s is None or s["need"] != t["need_key"] else str(len(s["kept"])) + ("" if whole else "*")
        g = have[t["id"]]
        by = [sum(j in x for x in g.values()) for j in JUDGES]
        waiting = sum(awaited(t["id"], id, x) for id, x in full[t["id"]].items())
        counts["screened"] += state != "-" and not state.endswith("*")
        counts["graded"] += bool(g) and not waiting
        print(f"{t['id']:6} {t['intent']:11} {state:>5} {len(g):7} " + " ".join(f"{n:7}" for n in by) + f" {sum(relevant(x) for x in g.values()):8}{'?' if waiting or not g else ' '} {t['queries']['keywords']}")
    print(f"{counts['screened']} of {len(topics())} topics screened through the corpus, as far as the judges read (* is not), {counts['graded']} graded by every judge due to (? is not)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("screen")
    s.add_argument("--topic", nargs="+")
    s.add_argument("--jobs", type=int, default=8)
    g = sub.add_parser("grade")
    g.add_argument("--judge", nargs="+", choices=list(JUDGES))
    g.add_argument("--topic", nargs="+")
    g.add_argument("--jobs", type=int, default=4)
    g.add_argument("--no-pool", action="store_true", help="grade only what the screen kept")
    sub.add_parser("status")
    lab = sub.add_parser("label")
    lab.add_argument("-n", type=int, default=100, help="how many projects the session draws from")
    sub.add_parser("agreement")
    args = parser.parse_args()
    return {"screen": screen, "grade": grade, "status": status, "label": label, "agreement": agreement}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
