"""How well search ranks, scored on the judged topics (see eval_judge for the topics and judgments).

A topic is one searcher's need, typed several ways, with every project in
the collection judged for it. Each of its queries is searched and the top
DEPTH results scored against the judgments; a topic's score is the mean over
its three phrasings ("keywords", "question", "intent"), so that a ranking
is not credited for one lucky wording, and the worst of the three is
reported beside it. A topic's "typo" query is scored apart, against its
"keywords" query.

What is measured follows from what the searcher is collecting:

- P@10, nDCG@10: how much of the first page answers the need. nDCG uses the
  graded gain (eval_judge.gain). On this collection both are near their
  ceiling for most topics, so they show breakage more than progress.
- R@20, R@50: the share of a topic's relevant projects in the top 20 and 50.
  A topic has 18 relevant projects at the median, and a searcher looking for
  what has been done wants them all, so this is where rankings differ.
- advisors@10, @20, for "advisor" topics: the share of the advisors named on
  the topic's relevant projects who are named on a relevant result in the
  top 10 or 20. Ten results on the topic from one lab are one advisor.
  "recent" counts only advisors with a relevant project in the last RECENT
  years of the collection, the ones a student could still work with.
- fields@10, for "curiosity" topics: of the main disciplines the topic's
  relevant projects are filed under, the share that a relevant result in
  the top 10 comes from (out of at most 10).
- students@10, @20: the share of the students named on the topic's relevant
  projects, of those a professor could still hire (see enrolled), who are
  named on a relevant result in the top 10 or 20. This is what "hiring"
  topics are for, and is given for the others too, which are about subjects
  more than skills. Few topics have more than a handful of such students, so
  the report pools them: a topic counts by how many it has (see pooled).
  Beside the ranking, the site's two ways of asking for recent work are
  scored the same way (VIEWS): its results newest first, and its results from
  the last ENROLLED years alone.
- The topics of eval_judge.APART's intents ("hiring") have a line of their
  own and are in no other mean but the balanced one, so that adding them
  moves none of the others.
- Those means count every topic once, so an intent weighs by how many topics
  happen to have been written for it. The balanced means count every intent
  once, however many topics it has (see shares): over the same topics, which
  shows what the uneven numbers do, and with APART's intents too.
- Topics no project answers are left out of every mean above, since none of
  those measures is defined for them, and listed. For them the site can only
  do well by saying so, which it does not do; "separation" is how well the
  best dense score of a query tells them from the rest (the chance that an
  answerable query scores above an empty one), a ceiling on what a
  "no close matches" notice built on that score could do.

A result no judge graded was read by the screen alone and left out, and
counts as not relevant; "ungraded@10" says how many of those the first page
holds. If a new ranking raises it, grade them (eval_judge grade) before
believing the comparison.

run prints the report for one ranking: the site's ("hybrid"), or "bm25" or
"dense" alone. --save NAME keeps the per-query scores in
data/eval/runs/NAME.json, which git ignores. compare A B sets two saved runs
side by side: each measure's means, how many topics went up and down, and p
from a paired randomization test over topics (the chance of a difference
this large if the two rankings were the same); the same with every intent
counted once; then the topics that moved most. To judge a change to the ranking, save a run before it and one after.

Usage: uv run python -m eval_rank run [--ranker hybrid|bm25|dense] [--save NAME] [--topics]
       uv run python -m eval_rank compare A B [--measure R@20]
"""

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from statistics import mean, median

import eval_judge
from pipeline.records import same_person, surname_parts

RUNS = eval_judge.EVAL / "runs"
DEPTH = 50
FORMS = ("keywords", "question", "intent")
RECENT = 10
# A record this recent, counting its year and the collection's last, may name
# a student who has not graduated.
ENROLLED = 2
# The academic years a student of each level has left after the one a Leopold
# list gives it for.
YEARS_LEFT = {"senior": 0, "junior": 1, "sophomore": 2, "first-year": 3}
VIEWS = {"newest first": "students@20 newest first", "recent only": "students@20 recent only"}
MEASURES = ("P@10", "nDCG@10", "R@20", "R@50")
PERMUTATIONS = 10000


def dcg(gains: list[float]) -> float:
    return sum(g / math.log2(i + 2) for i, g in enumerate(gains))


def ndcg(ranked: list[str], gain: dict[str, float], k: int) -> float:
    ideal = dcg(sorted(gain.values(), reverse=True)[:k])
    return dcg([gain.get(id, 0.0) for id in ranked[:k]]) / ideal if ideal else 0.0


def recall(ranked: list[str], relevant: set[str], k: int) -> float:
    return len(relevant & set(ranked[:k])) / len(relevant)


def clusters(people: list[dict]) -> list[int]:
    """A cluster number for each {first, last}: those likely one person share
    one (pipeline.records.same_person). A name with no first name joins the
    only cluster that shares its surname, if there is exactly one."""
    number: list[int | None] = [None] * len(people)
    full = [i for i, x in enumerate(people) if x["first"]]
    for i in full:
        number[i] = next((number[j] for j in full if number[j] is not None and same_person(people[i], people[j])), i)
    for i, x in enumerate(people):
        if number[i] is None:
            sharing = {number[j] for j in full if surname_parts(x["last"]) & surname_parts(people[j]["last"])}
            number[i] = sharing.pop() if len(sharing) == 1 else i
    return number


def advisors(project: dict) -> list[dict]:
    """The advisors a project's records and listings name, each {first, last}."""
    found = [x for r in project["records"] for x in r["people"] if x["role"] == "advisor"]
    found += [x for e in project["entries"] for x in e["advisors"]]
    return [x for x in found if x["last"]]


def enrolled(project: dict, last: int, theses: list[dict]) -> list[dict]:
    """The students a project's records name, each {first, last}, who may not
    have graduated by the autumn of last, the collection's last year.

    A Leopold list says which class a student is in. Elsewhere the record's
    year is all there is, so this is a guess, and a generous one: many who
    present at Expo are seniors. theses are the students who have written an
    honors thesis, which is done as a senior, and are left out."""
    found = []
    for r in project["records"]:
        for x in r["people"]:
            if x["role"] != "student" or not x["last"]:
                continue
            left = YEARS_LEFT.get(x.get("level")) if r["source"] == "leopold" else None
            here = r["year"] + left >= last if left is not None else r["year"] > last - ENROLLED
            if here and not any(same_person(x, t) for t in theses):
                found.append(x)
    return found


def people_by_project(ids: list[str], people) -> dict[str, set[int]]:
    """For each project that names any of people(id), their numbers, one a person (see clusters)."""
    mentions = [(id, a) for id in ids for a in people(id)]
    named = defaultdict(set)
    for (id, _), c in zip(mentions, clusters([a for _, a in mentions])):
        named[id].add(c)
    return named


def people_recall(ranked: list[str], named: dict[str, set[int]], gold: set[int], k: int) -> float:
    return len({a for id in ranked[:k] for a in named.get(id, ())} & gold) / len(gold)


def randomization(deltas: list[float], seed: int = 0) -> float:
    """Two-sided p for the mean of paired differences, by flipping their signs."""
    observed = abs(sum(deltas))
    if not observed:
        return 1.0
    rng = random.Random(seed)
    hits = sum(abs(sum(d if rng.random() < 0.5 else -d for d in deltas)) >= observed - 1e-12 for _ in range(PERMUTATIONS))
    return hits / PERMUTATIONS


def separation(answerable: list[float], empty: list[float]) -> float | None:
    """The chance that a score from answerable is above one from empty."""
    if not answerable or not empty:
        return None
    return sum((a > e) + 0.5 * (a == e) for a in answerable for e in empty) / (len(answerable) * len(empty))


def score(ranker: str, index=None, views: bool = False) -> dict:
    """Every topic's queries searched and scored: {topics: {id: {intent, relevant, forms: {form: {measure: value}}}}, ...}.
    views scores the site's VIEWS as well, a search more for each."""
    import eval_index

    index = index or eval_index.load(q for t in eval_judge.topics() for q in t["queries"].values())
    texts = eval_judge.shown(index.corpus.projects)
    corpus = eval_judge.load(eval_judge.CORPUS)
    stale = sum(1 for r in corpus if texts.get(r["id"], {}).get("key") != r["key"]) + len(set(texts) - {r["id"] for r in corpus})
    if stale:
        print(f"warning: {stale} projects are new or changed since they were judged; run eval_judge screen and grade", file=sys.stderr)
    grades, lines = eval_judge.grades(corpus), eval_judge.grades(corpus, declined=True)
    screened = {r["topic"]: r for r in eval_judge.load(eval_judge.SCREEN)}
    by_id = {p["id"]: p for p in index.corpus.projects}
    year = {p["id"]: max(r["year"] for r in p["records"]) for p in index.corpus.projects}
    last = max(year.values())
    recent_from = last - RECENT + 1
    theses = [x for p in index.corpus.projects for r in p["records"] if r["source"] == "theses" for x in r["people"] if x["role"] == "student"]
    out = {"ranker": ranker, "judges": sorted({j for g in grades.values() for x in g.values() for j in x}), "topics": {}, "skipped": []}

    for t in eval_judge.topics():
        g = grades[t["id"]]
        if t["id"] not in screened or not g:
            out["skipped"].append(t["id"])
            continue
        relevant = {id for id, x in g.items() if eval_judge.relevant(x)}
        gain = {id: eval_judge.gain(x) for id, x in g.items() if eval_judge.relevant(x)}
        named = people_by_project(sorted(relevant), lambda id: advisors(by_id[id]))
        students = people_by_project(sorted(relevant), lambda id: enrolled(by_id[id], last, theses))
        gold_students = {c for cs in students.values() for c in cs}
        gold = {c for cs in named.values() for c in cs}
        gold_recent = {c for id, cs in named.items() if year[id] >= recent_from for c in cs}
        fields = {by_id[id]["disciplines"][0] for id in relevant if by_id[id]["disciplines"]}
        row = {
            "intent": t["intent"],
            "query": t["queries"]["keywords"],
            "relevant": len(relevant),
            "title_only": sum(not texts[id]["abstract"] for id in relevant),
            "unnamed": sum(id not in named for id in relevant),
            "advisors": len(gold),
            "students": len(gold_students),
            "awaited": sum(eval_judge.awaited(t["id"], id, x) for id, x in lines[t["id"]].items()),
            "one_judge": sum(len(g[id]) < len(eval_judge.JUDGES) for id in relevant),
            "forms": {},
        }
        for form, query in t["queries"].items():
            ranked = eval_judge.rankings(index, query, DEPTH)[ranker]
            m = {"best_dense": float(index.scores(query).dense.max()), "ungraded@10": sum(id not in g for id in ranked[:10])}
            if relevant:
                m |= {"P@10": len(relevant & set(ranked[:10])) / 10, "nDCG@10": ndcg(ranked, gain, 10), "R@20": recall(ranked, relevant, 20), "R@50": recall(ranked, relevant, 50)}
                for name, part in (("with abstract", {id for id in relevant if texts[id]["abstract"]}), ("title only", {id for id in relevant if not texts[id]["abstract"]})):
                    if part:
                        m[f"R@20 {name}"] = recall(ranked, part, 20)
                if gold:
                    m |= {f"advisors@{k}": people_recall(ranked, named, gold, k) for k in (10, 20)}
                if gold_recent:
                    m |= {f"recent advisors@{k}": people_recall(ranked, named, gold_recent, k) for k in (10, 20)}
                if gold_students:
                    m |= {f"students@{k}": people_recall(ranked, students, gold_students, k) for k in (10, 20)}
                    if views:
                        for view, asked in (("newest first", {"newest_first": True}), ("recent only", {"year_range": (last - ENROLLED + 1, last)})):
                            m[VIEWS[view]] = people_recall([p["id"] for p in index.search(query, n=20, **asked).results], students, gold_students, 20)
                if fields:
                    top = {by_id[id]["disciplines"][0] for id in ranked[:10] if id in relevant and by_id[id]["disciplines"]}
                    m["fields@10"] = len(top) / min(len(fields), 10)
            row["forms"][form] = m
        out["topics"][t["id"]] = row
    return out


def topic_score(row: dict, measure: str, worst: bool = False) -> float | None:
    values = [row["forms"][f][measure] for f in FORMS if measure in row["forms"].get(f, {})]
    return (min(values) if worst else mean(values)) if values else None


def average(rows: list[dict], measure: str, worst: bool = False) -> str:
    values = [v for r in rows if (v := topic_score(r, measure, worst)) is not None]
    return f"{mean(values):.3f}" if values else "    -"


def pooled(rows: list[dict], measure: str) -> float | None:
    """A students measure over every hireable student of the topics together."""
    scored = [(r["students"], v) for r in rows if r["students"] and (v := topic_score(r, measure)) is not None]
    return sum(n * v for n, v in scored) / sum(n for n, _ in scored) if scored else None


def shares(intents: list[str]) -> list[float]:
    """What each topic counts for in a balanced mean, given every topic's
    intent: each intent the same, shared evenly among its topics."""
    return [1 / len(set(intents)) / intents.count(i) for i in intents]


def balanced(rows: list[dict], measure: str) -> float:
    """A measure's mean over topics with every intent counted once."""
    return sum(w * topic_score(r, measure) for w, r in zip(shares([r["intent"] for r in rows]), rows))


def report(run: dict, per_topic: bool) -> None:
    every = run["topics"]
    apart = {k: r for k, r in every.items() if r["intent"] in eval_judge.APART}
    rows = {k: r for k, r in every.items() if k not in apart}
    answered = {k: r for k, r in rows.items() if r["relevant"]}
    empty = {k: r for k, r in rows.items() if not r["relevant"]}
    print(f"ranking: {run['ranker']}; {len(rows)} topics judged by {' and '.join(run['judges'])}, {len(answered)} with answers and {len(empty)} with none" + (f"; and {len(apart)} scored apart" if apart else ""))
    if run["skipped"]:
        print(f"not yet judged, so left out: {' '.join(run['skipped'])}")
    if waiting := sum(r["awaited"] for r in rows.values()):
        print(f"{waiting} projects still await a judge's grade; until then they count on the grades they have")
    if lone := sum(r["one_judge"] for r in rows.values()):
        print(f"{lone} of the {sum(r['relevant'] for r in rows.values())} relevant projects rest on one judge's grade")
    print(f"relevant projects a topic: median {median(r['relevant'] for r in answered.values()):.0f}, from {min(r['relevant'] for r in answered.values())} to {max(r['relevant'] for r in answered.values())}")

    print(f"\n{'intent':12} {'topics':>6} " + " ".join(f"{m:>8}" for m in MEASURES) + f" {'worst R@20':>11}")
    intents = list(dict.fromkeys(r["intent"] for r in answered.values()))
    for name, group in [(i, [r for r in answered.values() if r["intent"] == i]) for i in intents] + [("all", list(answered.values()))]:
        print(f"{name:12} {len(group):6} " + " ".join(f"{average(group, m):>8}" for m in MEASURES) + f" {average(group, 'R@20', worst=True):>11}")

    whole = list(answered.values())
    more = [r for r in apart.values() if r["relevant"]]
    print(f"\n{'weighting':32} " + " ".join(f"{m:>8}" for m in MEASURES))
    print(f"{'every topic once (all, above)':32} " + " ".join(f"{average(whole, m):>8}" for m in MEASURES))
    print(f"{'every intent once':32} " + " ".join(f"{balanced(whole, m):8.3f}" for m in MEASURES))
    if more:
        print(f"{'  and ' + ', '.join(dict.fromkeys(r['intent'] for r in more)):32} " + " ".join(f"{balanced(whole + more, m):8.3f}" for m in MEASURES))
    print(f"share of the first by intent, where the second gives each {1 / len(intents):.0%}: " + ", ".join(f"{i} {sum(r['intent'] == i for r in whole) / len(whole):.0%}" for i in intents))

    adv = [r for r in answered.values() if r["intent"] == "advisor"]
    if adv:
        print(f"\nadvisor topics: {mean(r['advisors'] for r in adv):.1f} advisors named on a topic's relevant projects; {sum(r['unnamed'] for r in adv) / sum(r['relevant'] for r in adv):.0%} of those projects name none")
        print("  " + "  ".join(f"{m} {average(adv, m)}" for m in ("advisors@10", "advisors@20", "recent advisors@10", "recent advisors@20")))
    cur = [r for r in answered.values() if r["intent"] == "curiosity"]
    if cur:
        print(f"curiosity topics: fields@10 {average(cur, 'fields@10')}")

    columns = {"@10": "students@10", "@20": "students@20"} | {f"{v}, @20": m for v, m in VIEWS.items()}
    print(f"\n{'students to hire':16} {'topics':>6} {'with any':>8} {'students':>8} " + " ".join(f"{c:>17}" for c in columns))
    for name, group in (("topics above", list(answered.values())), *((i, [r for r in apart.values() if r["intent"] == i]) for i in dict.fromkeys(r["intent"] for r in apart.values()))):
        shares = [pooled(group, m) for m in columns.values()]
        print(f"{name:16} {len(group):6} {sum(r['students'] > 0 for r in group):8} {sum(r['students'] for r in group):8} " + " ".join(f"{'-':>17}" if s is None else f"{s:17.3f}" for s in shares))
    for i in dict.fromkeys(r["intent"] for r in apart.values()):
        group = [r for r in apart.values() if r["intent"] == i and r["relevant"]]
        print(f"{i} topics, {len(group)} with answers: " + "  ".join(f"{m} {average(group, m)}" for m in MEASURES))

    print(f"\n{'phrasing':12} {'topics':>6} " + " ".join(f"{m:>8}" for m in MEASURES))
    for form in FORMS:
        group = [r["forms"][form] for r in answered.values()]
        print(f"{form:12} {len(group):6} " + " ".join(f"{mean(x[m] for x in group):8.3f}" for m in MEASURES))
    typo = [r["forms"] for r in answered.values() if "typo" in r["forms"]]
    if typo:
        print(f"{'typo':12} {len(typo):6} " + " ".join(f"{mean(x['typo'][m] for x in typo):8.3f}" for m in MEASURES))
        print(f"{'its keywords':12} {len(typo):6} " + " ".join(f"{mean(x['keywords'][m] for x in typo):8.3f}" for m in MEASURES))

    total = sum(r["relevant"] for r in answered.values())
    print(f"\n{sum(r['title_only'] for r in answered.values()) / total:.0%} of relevant projects show only a title. R@20 over them {average(list(answered.values()), 'R@20 title only')}, over those with an abstract {average(list(answered.values()), 'R@20 with abstract')}")
    print(f"ungraded@10: {mean(x['ungraded@10'] for r in rows.values() for x in r['forms'].values()):.2f} of a first page's results were left out by the screen and never graded")

    if empty:
        best = lambda group: [x["best_dense"] for r in group.values() for f, x in r["forms"].items() if f in FORMS]
        s = separation(best(answered), best(empty))
        print(f"\ntopics no project answers: {', '.join(r['query'] for r in empty.values())}")
        print(f"separation by best dense score: {s:.2f}" if s is not None else "")

    if per_topic:
        print(f"\n{'topic':6} {'intent':11} {'rel':>4} {'hire':>4} " + " ".join(f"{m:>8}" for m in MEASURES) + "  query")
        for k, r in every.items():
            print(f"{k:6} {r['intent']:11} {r['relevant']:4} {r['students']:4} " + " ".join(f"{topic_score(r, m):8.3f}" if r["relevant"] else f"{'-':>8}" for m in MEASURES) + f"  {r['query']}")


def compare(a: dict, b: dict, name_a: str, name_b: str, measure: str) -> None:
    shared = [k for k in a["topics"] if k in b["topics"] and a["topics"][k]["relevant"]]
    apart = [k for k in shared if a["topics"][k]["intent"] in eval_judge.APART]
    print(f"{name_a} ({a['ranker']}) against {name_b} ({b['ranker']}) on {len(shared) - len(apart)} topics with answers" + (f", and {len(apart)} apart, in the students measures and the balanced ones alone" if apart else ""))
    print(f"{'measure':20} {name_a[:10]:>10} {name_b[:10]:>10} {'change':>8} {'up':>4} {'down':>5} {'p':>7}")
    for m in MEASURES + ("advisors@10", "advisors@20", "recent advisors@10", "fields@10", "students@10", "students@20"):
        # As in the report: advisor measures over advisor topics, fields over curiosity topics.
        # Students are over every topic with any, each counted once and not pooled, as the test needs.
        only = "advisor" if "advisors" in m else "curiosity" if m.startswith("fields") else None
        over = shared if m.startswith("students") else [k for k in shared if k not in apart]
        pairs = [(x, y) for k in over if only in (None, a["topics"][k]["intent"]) and (x := topic_score(a["topics"][k], m)) is not None and (y := topic_score(b["topics"][k], m)) is not None]
        if len(pairs) < 2:
            continue
        deltas = [y - x for x, y in pairs]
        print(f"{m:20} {mean(x for x, _ in pairs):10.3f} {mean(y for _, y in pairs):10.3f} {mean(deltas):+8.3f} {sum(d > 1e-9 for d in deltas):4} {sum(d < -1e-9 for d in deltas):5} {randomization(deltas):7.3f}")
    print(f"\nevery intent once, {', '.join(eval_judge.APART)} too:")
    weights = shares([a["topics"][k]["intent"] for k in shared])
    for m in MEASURES:
        pairs = [(topic_score(a["topics"][k], m), topic_score(b["topics"][k], m)) for k in shared]
        # Weighing the differences before their signs are flipped tests the weighted mean itself.
        deltas = [w * (y - x) for w, (x, y) in zip(weights, pairs)]
        print(f"{m:20} {sum(w * x for w, (x, _) in zip(weights, pairs)):10.3f} {sum(w * y for w, (_, y) in zip(weights, pairs)):10.3f} {sum(deltas):+8.3f} {'':10} {randomization(deltas):7.3f}")
    moved = sorted(((topic_score(b["topics"][k], measure) - topic_score(a["topics"][k], measure), k) for k in shared), key=lambda x: -abs(x[0]))
    print(f"\ntopics that moved most on {measure}:")
    for d, k in moved[:10]:
        if abs(d) > 1e-9:
            print(f"  {d:+.3f}  {k}  {a['topics'][k]['query']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--ranker", choices=("hybrid", "bm25", "dense"), default="hybrid")
    r.add_argument("--save", metavar="NAME")
    r.add_argument("--topics", action="store_true", help="also list every topic's scores")
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--measure", default="R@20", help="the measure to list the topics that moved most on")
    args = parser.parse_args()
    if args.cmd == "run":
        run = score(args.ranker, views=args.ranker == "hybrid")
        if not run["topics"]:
            raise SystemExit("no topic has been judged; run eval_judge screen and grade")
        report(run, args.topics)
        if args.save:
            RUNS.mkdir(parents=True, exist_ok=True)
            (RUNS / f"{args.save}.json").write_text(json.dumps(run))
    else:
        compare(json.loads((RUNS / f"{args.a}.json").read_text()), json.loads((RUNS / f"{args.b}.json").read_text()), args.a, args.b, args.measure)
    return 0


if __name__ == "__main__":
    sys.exit(main())
