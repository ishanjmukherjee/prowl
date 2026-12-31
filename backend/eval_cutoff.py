"""Judged relevance, and the cutoff that decides which projects are a query's results.

Search ranks every project for a query, so a ranking alone says nothing of
where the results stop. A fixed number of results cannot say it either: a
query as narrow as "event study" has a handful of answers and one as broad
as "biology" a thousand. Search instead keeps the projects whose chance of
being relevant is at least search.CUTOFF (see search.Index.relevance), a
logistic of three things it already computes: a project's dense score, how
far that falls below the best project's, and the share of the query's words
it holds, weighted by IDF. This file samples results to judge, has a model
judge them, and fits those weights to the judgments.

data/eval/relevance.jsonl holds the judgments, one row per (query, project):
{query, set, id, rank, weight, grade, second}.

- The queries are those of data/eval/broad.jsonl ("broad") and
  data/eval/known_items.jsonl ("known"), and of
  data/eval/relevance_queries.jsonl: "topic", one to four words, from
  fields to methods; "name", four advisors; "stray", queries the index has
  little or nothing on (gibberish, "the", "best pizza in chicago"), without
  which the weights learned that the top of every ranking is relevant and
  gave gibberish results; and "logged", searches visitors settled on in the
  query log from 2026-11-13, where the log then began, to 2026-12-18. Those were read before
  they went in: names of people, which pin rather than rank, half-typed
  words ("glioblas") and anything that might be a name ("Puma") were left
  out, and typos ("trasnformers") kept.
- Each query's ranking (search in mode "ranking") was sampled in strata: every
  one of its first 30 projects, then one in 4 to rank 100, one in 12 to 300,
  one in 40 to 1,000 and one in 400 after, from a random start. weight is
  how many projects a sampled one stands for, so the relevant projects of a
  query, and those a cutoff keeps, are estimated over all of them. rank is
  where the project stood when it was sampled; id is the project's (its head
  record's).
- grade is the judgment of Claude Sonnet under prompts/relevance.md, which
  reads what a result shows (title, sources, department, disciplines and
  the first 700 characters of an abstract): 2 for what the query asks for,
  1 for a fair result, 0 for a wrong one. The results of one query were
  judged in batches of about 25, shuffled so that rank does not show.
  second is Codex's grade, for one batch in five, to measure how far two
  judges agree: when first measured (4,030 rows) they gave the same grade to
  83%, agreed whether a result is relevant at all (grade 1 or 2) on 88%
  (Cohen's kappa 0.73), and on whether it is a 2 on 95% (kappa 0.81). No
  cutoff can agree with a judge much better than another judge does.
- The judge calls many far-down results fair for a vague query ("region",
  "academics", "future"), and one such result at rank 3,000 stands for 400,
  so recall of grade 1 or 2 is low for any cutoff on those queries and
  says little. --grade 2 scores against what was asked alone.
- Judgments are of the index when the query was sampled; projects added
  since have none, so a query's relevant projects are estimated over the
  projects it had then.

fit reads the judgments, recomputes the features from the index as it is,
and fits the weights by logistic regression, weighting each judged project
by its weight and each query equally, with "relevant" as grade 1 or 2. It
reports, over five folds of queries (the weights fitted without the queries
scored), each query's precision and recall of relevant projects (estimated
with the weights) and how many projects the cutoff keeps, averaged by set,
beside fixed numbers of results. --hold SET instead scores one set with
weights fitted on the others: with "logged", how weights fitted on queries
written for the purpose do on what visitors type. Search keeps a pinned
project (see people.People.pins) whatever its chance, as fit does.

topics scores the weights in search.RELEVANCE for the model that embeds the
queries (see eval_index) at a range of cutoffs on the
ranking eval's topics (eval_judge), which were judged in full by other
judges against a written need, and are not fitted on: there a project is
relevant when both judges give it a 2 or more (eval_judge.relevant), and
fair when every judge that graded it gives it a 1 or more (the second judge
grades few of the first's 1s: eval_judge.CONFIRM). For each cutoff it gives,
over the phrasings of the topics that have relevant projects, how many
projects are kept, precision and recall of relevant ones, and F2, which
counts recall twice as much as precision; the precision of fair ones; and how many are
kept for the topics that have none relevant. search.CUTOFF is chosen from it.

Usage:
  uv run python -m eval_cutoff sample DIR    rank and sample each query not yet judged, writing what to judge to DIR
  uv run python -m eval_cutoff judge DIR [--cli claude|codex] [--every K]
                                             judge DIR's batches with that CLI (where it is signed in); resumable
  uv run python -m eval_cutoff merge DIR     add DIR's judgments to data/eval/relevance.jsonl
  uv run python -m eval_cutoff fit [--queries] [--hold SET] [--grade 1|2]
  uv run python -m eval_cutoff topics
"""

import argparse
import json
import random
import re
import subprocess
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from pipeline.records import DATA_DIR

JUDGED = DATA_DIR / "eval" / "relevance.jsonl"
QUERIES = [(DATA_DIR / "eval" / "broad.jsonl", "broad"), (DATA_DIR / "eval" / "known_items.jsonl", "known"), (DATA_DIR / "eval" / "relevance_queries.jsonl", None)]
PROMPT = Path(__file__).resolve().parent.parent / "prompts" / "relevance.md"
STRATA = [(0, 30, 1), (30, 100, 4), (100, 300, 12), (300, 1000, 40), (1000, None, 400)]
BATCH = 25
ABSTRACT = 700  # characters of an abstract the judge reads
FOLDS = 5
TOP_N = (10, 20, 50, 100, 200)
CUTOFFS = (0.3, 0.5, 0.7)  # the chances of relevance to report a cutoff at
TOPIC_CUTOFFS = (0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9)


def queries() -> list[dict]:
    out = []
    for path, kind in QUERIES:
        for row in map(json.loads, path.open()):
            out.append({"query": row["query"], "set": kind or row["set"]})
    return out


def shown(p: dict) -> str:
    """What the judge reads of a project: what its result shows."""
    from search import TAGS, public

    r = public(p)
    tags = ", ".join(f"{TAGS[x['source']]} {x['year']}" for x in r["records"])
    abstract = None
    for x in r["records"]:
        for e in x.get("listings", []):
            abstract = abstract or e["abstract"]
        abstract = abstract or x.get("abstract") or x.get("description")
    department = next((x["department"] for x in r["records"] if x.get("department")), None)
    text = f"Title: {r['title'] or '(untitled) ' + (r['made_title'] or '')}\nSources: {tags}"
    if department:
        text += f"\nDepartment: {department}"
    if r["disciplines"]:
        text += f"\nFiled under: {', '.join(r['disciplines'])}"
    if abstract:
        a = " ".join(abstract.split())
        text += f"\nAbstract: {a[:ABSTRACT]}{'…' if len(a) > ABSTRACT else ''}"
    return text


def sample(out: Path) -> None:
    """DIR/candidates.jsonl, each sampled project with its query, and
    DIR/batches.jsonl, the prompts to judge them in, for the queries not yet
    judged."""
    import eval_index
    from search import Mode

    rng = random.Random(0)
    out.mkdir(parents=True, exist_ok=True)
    judged = {json.loads(line)["query"] for line in JUDGED.open()} if JUDGED.exists() else set()
    index = eval_index.load(q["query"] for q in queries() if q["query"] not in judged)
    candidates = []
    for q in queries():
        if q["query"] in judged:
            continue
        ranked = index.search(q["query"], n=len(index.corpus.projects), mode=Mode.RANKING).results
        for lo, hi, step in STRATA:
            for rank in range(lo + rng.randrange(step), min(hi or len(ranked), len(ranked)), step):
                p = ranked[rank]
                candidates.append({**q, "id": p["id"], "rank": rank + 1, "weight": step, "text": shown(p)})
    with (out / "candidates.jsonl").open("w") as f:
        f.writelines(json.dumps(c) + "\n" for c in candidates)
    prompt = PROMPT.read_text()
    by_query = defaultdict(list)
    for k, c in enumerate(candidates):
        by_query[c["query"]].append(k)
    with (out / "batches.jsonl").open("w") as f:
        for query, keys in by_query.items():
            rng.shuffle(keys)
            size = -(-len(keys) // -(-len(keys) // BATCH))  # as even as batches of at most BATCH go
            for b in range(0, len(keys), size):
                part = keys[b : b + size]
                body = "\n\n".join(f"Result {n}\n{candidates[k]['text']}" for n, k in enumerate(part, 1))
                text = f"{prompt}\nQuery: {query}\n\n{body}\n\nThere are exactly {len(part)} results above, numbered 1 to {len(part)}. Reply with exactly {len(part)} lines."
                f.write(json.dumps({"keys": part, "prompt": text}) + "\n")
    print(f"{len(by_query)} queries, {len(candidates)} projects to judge")


def judge(out: Path, cli: str, every: int, jobs: int) -> None:
    """Judges every every-th batch of DIR/batches.jsonl with the CLI, adding
    each batch's grades to DIR/<cli>.jsonl as it is judged. A reply that does
    not grade each result once is asked for again, up to three times."""
    batches = [json.loads(line) for line in (out / "batches.jsonl").open()]
    path = out / f"{cli}.jsonl"
    done = {json.loads(line)["batch"] for line in path.open()} if path.exists() else set()
    lock = threading.Lock()
    command = {"claude": ["claude", "-p", "--model", "sonnet"], "codex": ["codex", "exec", "--skip-git-repo-check", "-s", "read-only", "-"]}[cli]

    def run(b: int) -> None:
        keys = batches[b]["keys"]
        for _ in range(3):
            reply = subprocess.run(command, input=batches[b]["prompt"], capture_output=True, text=True, timeout=600, cwd="/tmp").stdout
            grades = {int(m[1]): int(m[2]) for m in re.finditer(r"^\s*(\d+)\s+([012])\s*$", reply, re.M)}
            if sorted(grades) == list(range(1, len(keys) + 1)):
                with lock, path.open("a") as f:
                    f.write(json.dumps({"batch": b, "grades": {str(k): grades[n] for n, k in enumerate(keys, 1)}}) + "\n")
                return
        print(f"batch {b}: no usable reply")

    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(run, [b for b in range(0, len(batches), every) if b not in done]))


def merge(out: Path) -> None:
    candidates = [json.loads(line) for line in (out / "candidates.jsonl").open()]

    def grades(cli: str) -> dict[int, int]:
        path = out / f"{cli}.jsonl"
        return {int(k): g for line in path.open() for k, g in json.loads(line)["grades"].items()} if path.exists() else {}

    first, second = grades("claude"), grades("codex")
    missing = len(candidates) - len(first)
    judged = {json.loads(line)["query"] for line in JUDGED.open()} if JUDGED.exists() else set()
    with JUDGED.open("a") as f:
        for k, c in enumerate(candidates):
            if k in first and c["query"] not in judged:
                row = {key: c[key] for key in ("query", "set", "id", "rank", "weight")} | {"grade": first[k]}
                f.write(json.dumps(row | ({"second": second[k]} if k in second else {})) + "\n")
    print(f"{len(candidates) - missing} judged rows written" + (f"; {missing} not yet judged" if missing else ""))


def logistic(X: np.ndarray, y: np.ndarray, w: np.ndarray, ridge: float = 1e-3) -> np.ndarray:
    """Weights (the bias last) of a weighted logistic regression, by Newton's
    method on standardized features."""
    mu, sd = X.mean(axis=0), X.std(axis=0) + 1e-12
    Z = np.column_stack([(X - mu) / sd, np.ones(len(X))])
    beta = np.zeros(Z.shape[1])
    for _ in range(100):
        p = 1 / (1 + np.exp(-Z @ beta))
        grad = Z.T @ (w * (p - y)) + ridge * np.r_[beta[:-1], 0]
        hess = (Z * (w * p * (1 - p))[:, None]).T @ Z + ridge * np.diag(np.r_[np.ones(len(beta) - 1), 0])
        step = np.linalg.solve(hess, grad)
        beta -= step
        if np.abs(step).max() < 1e-10:
            break
    coef = beta[:-1] / sd
    return np.r_[coef, beta[-1] - coef @ mu]


def fit(per_query: bool, hold: str | None, grade: int) -> None:
    import eval_index
    import search
    from search import Mode

    rows = [json.loads(line) for line in JUDGED.open()]
    index = eval_index.load(r["query"] for r in rows)
    # A label is for a project's head record; follow it to the project that
    # holds that record now.
    project_of = {id: i for i, p in enumerate(index.corpus.projects) for id in [r["id"] for r in p["records"]] + [e["id"] for e in p["entries"]]}
    by_query: dict[str, dict] = {}
    for r in rows:
        if r["id"] in project_of:
            q = by_query.setdefault(r["query"], {"set": r["set"], "labels": {}})
            q["labels"].setdefault(project_of[r["id"]], (r["weight"], r["grade"]))

    both = [(r["grade"], r["second"]) for r in rows if "second" in r]
    if both:
        def kappa(f) -> float:
            pairs = [(f(a), f(b)) for a, b in both]
            seen = sum(a == b for a, b in pairs) / len(pairs)
            ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
            chance = sum(ca[v] * cb[v] for v in ca) / len(pairs) ** 2
            return (seen - chance) / (1 - chance)
        print(f"{len(rows)} judged rows over {len(by_query)} queries; the two judges' kappa on {len(both)}: relevant {kappa(lambda g: g >= 1):.2f}, a 2 {kappa(lambda g: g == 2):.2f}")

    features, pinned, rank = {}, {}, {}
    for query in by_query:
        # As search reads the query (see Index.scores).
        found = index.scores(query)
        scores, words = found.dense, found.coverage
        top = scores[np.isfinite(scores)].max()
        features[query] = (np.column_stack([np.where(np.isfinite(scores), scores, top), top - np.where(np.isfinite(scores), scores, top), words]), np.isfinite(scores), words)
        pinned[query] = np.zeros(len(index.corpus.projects), dtype=bool)
        pinned[query][[index.corpus.position[pid] for pid in index.people.pins(query)[0]]] = True
        ranked = index.search(query, n=len(index.corpus.projects), mode=Mode.RANKING).results
        rank[query] = np.full(len(index.corpus.projects), len(index.corpus.projects) + 1)
        rank[query][[index.corpus.position[p["id"]] for p in ranked]] = np.arange(1, len(ranked) + 1)

    def weights(train: list[str]) -> np.ndarray:
        X, y, w = [], [], []
        for query in train:
            F, scored, _ = features[query]
            labels = [(i, wt, g) for i, (wt, g) in by_query[query]["labels"].items() if scored[i]]
            total = sum(wt for _, wt, _ in labels)
            for i, wt, g in labels:
                X.append(F[i] * [1, -1, 1])  # the gap counts against
                y.append(g >= 1)
                w.append(wt / total)
        return logistic(np.array(X), np.array(y, dtype=float), np.array(w))

    def chance(query: str, beta: np.ndarray) -> np.ndarray:
        F, scored, words = features[query]
        return np.where(scored, 1 / (1 + np.exp(-(F * [1, -1, 1] @ beta[:3] + beta[3]))), (words >= 1 - 1e-9).astype(float))

    names = list(by_query)
    rng = random.Random(0)
    rng.shuffle(names)
    held_out = {}
    if hold:
        # Every query of the held set scored with weights fitted on the other sets alone.
        test = [q for q in names if by_query[q]["set"] == hold]
        beta = weights([q for q in names if q not in test])
        held_out = {q: chance(q, beta) for q in test}
    else:
        for k in range(FOLDS):
            test = names[k::FOLDS]
            beta = weights([q for q in names if q not in test])
            held_out |= {q: chance(q, beta) for q in test}

    reported = {q: v for q, v in by_query.items() if q in held_out}

    def scored(kept_of) -> dict[str, tuple[float, float, int]]:
        out = {}
        for query, q in reported.items():
            kept = kept_of(query) | pinned[query]
            labels = [(kept[i], wt, g >= grade) for i, (wt, g) in q["labels"].items()]
            relevant = sum(wt for _, wt, rel in labels if rel)
            hit = sum(wt for k, wt, rel in labels if k and rel)
            shown = sum(wt for k, wt, _ in labels if k)
            out[query] = (hit / shown if shown else 1.0, hit / relevant if relevant else 1.0, int(kept.sum()))
        return out

    rules = {f"top {n}": scored(lambda query, n=n: rank[query] <= n) for n in TOP_N}
    for cutoff in sorted({*CUTOFFS, search.CUTOFF}):
        rules[f"chance >= {cutoff} (held out)"] = scored(lambda query, cutoff=cutoff: held_out[query] >= cutoff)
    model = index.dense.embedder("")
    current = np.array([search.RELEVANCE[model][k] for k in ("dense", "gap", "words", "bias")])
    rules["search.RELEVANCE"] = scored(lambda query: chance(query, current) >= search.CUTOFF)

    sets = sorted({q["set"] for q in reported.values()})
    print(f"\nprecision / recall / F1 of projects graded {'1 or 2' if grade == 1 else '2'}, and the median number kept; each query counts once")
    print(f"{'':28}" + "".join(f"{s + ' (' + str(sum(s in (q['set'], 'all') for q in reported.values())) + ')':>26}" for s in [*sets, "all"]))
    for name, result in rules.items():
        cells = []
        for s in [*sets, "all"]:
            got = [v for query, v in result.items() if s == "all" or reported[query]["set"] == s]
            p, r = np.mean([g[0] for g in got]), np.mean([g[1] for g in got])
            f1 = np.mean([2 * g[0] * g[1] / (g[0] + g[1]) if g[0] + g[1] else 0 for g in got])
            cells.append(f"{p:.2f} {r:.2f} {f1:.2f} {np.median([g[2] for g in got]):5.0f}")
        print(f"{name:28}" + "".join(f"{c:>26}" for c in cells))

    beta = weights(names)
    print(f'\nfitted on every query, embedded with {model}: {{"dense": {beta[0]:.2f}, "gap": {beta[1]:.2f}, "words": {beta[2]:.2f}, "bias": {beta[3]:.2f}}}')
    if per_query:
        held = rules[f"chance >= {search.CUTOFF} (held out)"]
        print(f"\n{'query':48} {'set':6} {'relevant':>8} {'kept':>6} {'P':>5} {'R':>5}")
        for query, q in reported.items():
            relevant = sum(wt for wt, g in q["labels"].values() if g >= grade)
            p, r, k = held[query]
            print(f"{query[:48]:48} {q['set']:6} {relevant:8.0f} {k:6} {p:5.2f} {r:5.2f}")


def topics() -> None:
    import eval_index
    import eval_judge
    import search

    index = eval_index.load(q for t in eval_judge.topics() for form, q in t["queries"].items() if form != "typo")
    judged = eval_judge.grades()
    queries = []
    for topic in eval_judge.topics():
        if topic["intent"] in eval_judge.APART:
            continue
        relevant = np.zeros(len(index.corpus.projects), dtype=bool)
        fair = np.zeros(len(index.corpus.projects), dtype=bool)
        for project, by_judge in judged.get(topic["id"], {}).items():
            if project in index.corpus.position:
                relevant[index.corpus.position[project]] = eval_judge.relevant(by_judge)
                fair[index.corpus.position[project]] = min(by_judge.values()) >= 1
        for form, query in topic["queries"].items():
            if form == "typo":  # scored apart in eval_rank, against its keywords
                continue
            found = index.scores(query)
            chance = index.relevance(found.dense, found.coverage, found.model)
            pinned = np.zeros(len(index.corpus.projects), dtype=bool)
            pinned[[index.corpus.position[p] for p in index.people.pins(query)[0] if p in index.corpus.position]] = True
            queries.append((chance, pinned, relevant, fair))
    answered = sum(q[2].any() for q in queries)
    print(f"{len(queries)} phrasings of the topics, {answered} of them of topics with relevant projects; means over those, medians of the numbers kept\n")
    print(f"{'cutoff':>7} {'kept':>5} {'P':>5} {'R':>5} {'F2':>6} {'P fair':>7} {'kept where none relevant':>25}")
    for cutoff in TOPIC_CUTOFFS:
        got, empty = [], []
        for chance, pinned, relevant, fair in queries:
            kept = (chance >= cutoff) | pinned
            if not relevant.any():
                empty.append(kept.sum())
                continue
            n = kept.sum()
            got.append((n, (kept & relevant).sum() / n if n else 0.0, (kept & relevant).sum() / relevant.sum(), (kept & fair).sum() / n if n else 0.0))
        got = np.array(got)
        p, r = got[:, 1].mean(), got[:, 2].mean()
        mark = " <- search.CUTOFF" if cutoff == search.CUTOFF else ""
        print(f"{cutoff:7} {np.median(got[:, 0]):5.0f} {p:5.2f} {r:5.2f} {5 * p * r / (4 * p + r):6.3f} {got[:, 3].mean():7.2f} {np.median(empty):25.0f}{mark}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("sample", "judge", "merge"):
        p = sub.add_parser(name)
        p.add_argument("dir", type=Path)
        if name == "judge":
            p.add_argument("--cli", choices=("claude", "codex"), default="claude")
            p.add_argument("--every", type=int, default=1, help="judge only every K-th batch")
            p.add_argument("--jobs", type=int, default=8)
    p = sub.add_parser("fit")
    p.add_argument("--queries", action="store_true", help="also list each query's estimated relevant projects and what the held-out cutoff keeps")
    p.add_argument("--grade", type=int, choices=(1, 2), default=1, help="score against results of at least this grade (the weights are always fitted to grade 1 or 2)")
    p.add_argument("--hold", metavar="SET", help="score only this set's queries, with weights fitted on the other sets")
    sub.add_parser("topics")
    args = parser.parse_args()
    if args.command == "sample":
        sample(args.dir)
    elif args.command == "judge":
        judge(args.dir, args.cli, args.every, args.jobs)
    elif args.command == "merge":
        merge(args.dir)
    elif args.command == "topics":
        topics()
    else:
        fit(args.queries, args.hold, args.grade)


if __name__ == "__main__":
    main()
