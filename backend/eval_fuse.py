"""What a change to search's ranking constants would do, on every check at once.

Each setting gives a value to every constant of search named with --vary
(W_DENSE, RRF_K, MIN_TYPO, MIN_BEGUN, W_DOC, W_QUERY: any that search reads
as it answers, not one the index is built with), in every combination of
the values listed, beside the values search has now. A setting costs
seconds, because what no setting changes is kept: each query's embedding,
in data/eval/work across runs, and the people it pins.

For each setting it prints:

- the judged topics (eval_rank): the means over topics of P@10, nDCG@10,
  R@20 and R@50, and p for nDCG@10 and R@20, by eval_rank's paired
  randomization test against search's own values.
- "typo": nDCG@10, with its p, and R@20 over the topics' misspelled queries.
- "half typed": P@10 and R@20 of each topic's keywords query less its last
  HALF letters, against the topic's judgments. Results update as a visitor
  types, so the site answers more unfinished words than whole queries, and
  no topic has one.
- the floors: eval_names (hit@1, hit@5 and MRR, and how many queries' first
  relevant result moved up and down) and eval_topics' known items (hit@1,
  hit@5 and MRR). Neither says a ranking got better; a ranking that lowers
  either broke something the topics cannot see, since no topic is a name
  or one project's wording.

and then which settings pass the bar a change is held to, each part named
in the last column:

- floors: no floor measure is lower than under search's own values.
- gain: nDCG@10 and R@20 over the topics are both higher, each with p below
  ALPHA, and neither P@10 nor R@50 is lower. With --target typo, for a
  change that touches only misspelled queries: their nDCG@10 is higher so,
  and no topic mean is lower.
- plateau: every setting one step away along one constant also has them
  higher. The topics are few and the surface is noisy, so its highest point
  is partly luck; a setting is worth taking when its neighbours would have
  done too.
- held out: the topics are split in FOLDS. For each, the setting that does
  best on the others, of those that keep the floors, is scored on it, and
  the gain over all of them must be above zero with p below ALPHA. This is
  what choosing by the sweep is worth on topics it did not see, and is
  printed once, for the sweep and not for a setting.

Usage: uv run python -m eval_fuse --vary W_DENSE 0.7 0.9 [--vary NAME VALUE ...] [--target typo]
"""

import argparse
import functools
import itertools
import random
from statistics import mean

import numpy as np

import eval_judge
import eval_names
import eval_rank
import eval_topics
import search

CACHE = eval_judge.WORK / "fuse" / "embeddings.npz"
ALPHA = 0.05
FOLDS = 5
HALF = 2
MIN_HALF = 6  # letters of the last word of a query that is scored half typed
TARGETS = {"topics": ("nDCG@10", "R@20"), "typo": ("typo nDCG@10",)}


def prepared():
    """An index that keeps what no setting changes, and what saves it: each
    query's embedding, its dense scores under the weights they were made
    with, and its pins."""
    index = search.Index.load()
    model = f"{search.QUERY_MODEL} {search.QUERY_MODEL_REVISION}"
    saved = {}
    if CACHE.exists():
        with np.load(CACHE) as z:
            if str(z["model"]) == model:
                saved = dict(zip(z["queries"].tolist(), z["vectors"]))
    embed, dense = index.dense.embed, index.dense.scores

    def remembered(query: str) -> np.ndarray:
        if query not in saved:
            saved[query] = embed(query)
        return saved[query]

    scores = functools.cache(lambda query, *weights: dense(query))
    index.dense.embed = remembered
    index.dense.scores = lambda query: scores(query, search.W_DOC, search.W_QUERY)
    index.people.pins = functools.cache(index.people.pins)
    index.scores.cache_clear()  # none kept from the dense side replaced above

    def save() -> None:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        np.savez(CACHE, model=model, queries=np.array(list(saved)), vectors=np.array(list(saved.values())))

    return index, save


def measured(index, names: list[dict], known: list[dict], judged: dict[str, set[str]]) -> dict:
    """Every check under search's constants as they stand: per topic its
    scores, and per name and known-item query the rank of its answer."""
    run = eval_rank.score("hybrid", index)
    topics = {}
    for k, row in run["topics"].items():
        if row["relevant"]:
            topics[k] = {m: eval_rank.topic_score(row, m) for m in eval_rank.MEASURES}
            if "typo" in row["forms"]:
                topics[k] |= {f"typo {m}": row["forms"]["typo"][m] for m in ("nDCG@10", "R@20")}
            words = row["query"].split()
            if len(words[-1]) >= MIN_HALF:
                ranked = eval_judge.rankings(index, row["query"][:-HALF], eval_rank.DEPTH)["hybrid"]
                topics[k] |= {"half P@10": len(judged[k] & set(ranked[:10])) / 10, "half R@20": eval_rank.recall(ranked, judged[k], 20)}
    return {"topics": topics, "names": [first for first, _ in eval_names.ranks(index, names)], "known": [first for first, _ in eval_topics.found(index, known)]}


def floors(m: dict) -> dict[str, float]:
    out = {}
    for name, firsts in (("names", m["names"]), ("known", m["known"])):
        out |= {f"{name} hit@1": mean(f == 1 for f in firsts), f"{name} hit@5": mean(f is not None and f <= 5 for f in firsts), f"{name} MRR": mean(1 / f if f else 0.0 for f in firsts)}
    return out


def over(m: dict, measure: str) -> dict[str, float]:
    return {k: t[measure] for k, t in m["topics"].items() if measure in t}


def change(m: dict, base: dict, measure: str) -> tuple[float, float]:
    """A measure's mean change from base over the topics that have it, and its p."""
    a, b = over(base, measure), over(m, measure)
    deltas = [b[k] - a[k] for k in a]
    return mean(deltas), eval_rank.randomization(deltas)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--vary", nargs="+", action="append", default=[], metavar=("NAME", "VALUE"), help="a constant of search and the values to try for it")
    parser.add_argument("--target", choices=tuple(TARGETS), default="topics", help="what a setting must gain on to pass the bar")
    args = parser.parse_args()
    constants = [v[0] for v in args.vary]
    now = tuple(getattr(search, c) for c in constants)
    values = [sorted({type(x)(float(v)) for v in vary[1:]} | {x}) for vary, x in zip(args.vary, now)]
    settings = list(itertools.product(*values))
    target = TARGETS[args.target]

    index, save = prepared()
    names, known = eval_names.load(), eval_topics.known()
    grades = eval_judge.grades(eval_judge.load(eval_judge.CORPUS))
    judged = {t: {id for id, x in g.items() if eval_judge.relevant(x)} for t, g in grades.items()}
    results = {}
    for setting in settings:
        for c, v in zip(constants, setting):
            setattr(search, c, v)
        # Both keep what the constants just changed (see Index.scores).
        index.spelling.meant.cache_clear()
        index.scores.cache_clear()
        results[setting] = measured(index, names, known, judged)
    for c, v in zip(constants, now):
        setattr(search, c, v)
    save()

    base = results[now]
    kept = {s: all(v >= floors(base)[k] - 1e-9 for k, v in floors(m).items()) for s, m in results.items()}
    higher = {s: all(change(m, base, t)[0] > 1e-9 for t in target) for s, m in results.items()}
    gained = {s: higher[s] and all(change(m, base, t)[1] < ALPHA for t in target) and all(change(m, base, t)[0] > -1e-9 for t in eval_rank.MEASURES) for s, m in results.items()}

    def neighbours(s: tuple) -> list[tuple]:
        steps = [values[i][j] for i, v in enumerate(s) for j in (values[i].index(v) - 1, values[i].index(v) + 1) if 0 <= j < len(values[i])]
        places = [i for i, v in enumerate(s) for j in (values[i].index(v) - 1, values[i].index(v) + 1) if 0 <= j < len(values[i])]
        return [s[:i] + (v,) + s[i + 1 :] for i, v in zip(places, steps)]

    plateau = {s: all(higher[n] or n == now for n in neighbours(s)) for s in results}

    columns = ("P@10", "nDCG@10", "R@20", "R@50")
    print(f"{' '.join(constants) or 'setting':24} " + " ".join(f"{c:>7}" for c in columns) + f" {'p':>6} {'p':>6} | {'typo nDCG':>9} {'p':>6} {'R@20':>5} | {'half P@10':>9} {'R@20':>5} | {'names @1':>8} {'@5':>5} {'MRR':>6} {'up':>3} {'down':>4} | {'known @1':>8} {'@5':>5} {'MRR':>6} | bar")
    for s, m in results.items():
        f = floors(m)
        up = sum((1 / a if a else 0) > (1 / b if b else 0) + 1e-9 for a, b in zip(m["names"], base["names"]))
        down = sum((1 / a if a else 0) < (1 / b if b else 0) - 1e-9 for a, b in zip(m["names"], base["names"]))
        bar = "now" if s == now else " ".join(w for w, ok in (("floors", kept[s]), ("gain", gained[s]), ("plateau", gained[s] and plateau[s])) if ok) or "-"
        print(
            f"{' '.join(f'{v:g}' for v in s):24} "
            + " ".join(f"{mean(over(m, c).values()):7.3f}" for c in columns)
            + f" {change(m, base, 'nDCG@10')[1]:6.3f} {change(m, base, 'R@20')[1]:6.3f}"
            + f" | {mean(over(m, 'typo nDCG@10').values()):9.3f} {change(m, base, 'typo nDCG@10')[1]:6.3f} {mean(over(m, 'typo R@20').values()):5.3f}"
            + f" | {mean(over(m, 'half P@10').values()):9.3f} {mean(over(m, 'half R@20').values()):5.3f}"
            + f" | {f['names hit@1']:8.4f} {f['names hit@5']:5.3f} {f['names MRR']:6.4f} {up:3} {down:4}"
            + f" | {f['known hit@1']:8.3f} {f['known hit@5']:5.3f} {f['known MRR']:6.4f} | {bar}"
        )

    # Held out: the best floor-keeping setting on the other folds, scored on each fold's own topics.
    score = lambda s, k: mean(results[s]["topics"][k][t] for t in target)
    topics = sorted(over(base, target[0]))
    random.Random(0).shuffle(topics)
    deltas, picks = [], []
    for fold in (topics[i::FOLDS] for i in range(FOLDS)):
        rest = [k for k in topics if k not in fold]
        pick = max((s for s in results if kept[s]), key=lambda s: mean(score(s, k) for k in rest))
        picks.append(pick)
        deltas += [score(pick, k) - score(now, k) for k in fold]
    if len(results) > 1:
        chosen = ", ".join(f"{' '.join(f'{v:g}' for v in s)} ({picks.count(s)})" for s in dict.fromkeys(picks))
        print(f"\nheld out over {FOLDS} folds of {len(topics)} topics: the mean of {' and '.join(target)} changes by {mean(deltas):+.4f} (p {eval_rank.randomization(deltas):.3f}); chosen: {chosen}")


if __name__ == "__main__":
    main()
