"""Hybrid search over projects: BM25 and dense retrieval, fused.

- BM25 covers every project: title, people, advisors, abstracts (and what a
  fellowship's faculty wrote of their project), and the
  card's fields, concepts, acronyms and generated queries (not the gloss).
- Dense: the query is embedded with INDEX_MODEL, as the index is, or, where
  that can't be had, on the CPU with QUERY_MODEL, which shares its space (see
  query_vectors), and a project scores
  max(W_DOC * best of its document and summary sims, W_SKILLS * the sim of
  what its student has shown they can do (pipeline.skills), W_QUERY * best
  generated-query sim). Projects whose title-only card is a refusal have no
  vectors and are found by BM25 alone.

A query word that no project uses gives BM25 nothing to match, so it ranks
on the query's other words alone, and the fused first page fills with
projects on half the query ("sleep and memroy" with projects on sleep). Such
a word is therefore read as one the projects do use (see Spelling.meant), the
word it begins or else one a typo away, and the query is searched as if
that word had been typed ("sleep and memory"): by both sides, and in
deciding where the results end.

The two are fused by score (see fuse): a project's fused score is W_DENSE
of its dense score and the rest of its BM25 score, each as a share of the
best project's for the query. A query that may name someone
(people.People.may_name) is fused by rank instead (RRF: each ranking gives
a project 1 / (RRF_K + its rank there)), as every query once was. The dense
side cannot read a name, so its scores for one say nothing, and by rank
they cannot outvote BM25's matches on the name. docs/search.md has what
each was measured against.

The query model cannot read many acronyms, lowercase ones especially: it
splits "qpcr" into "q", "pc" and "r" and matches quantum physics. So before
embedding, each word of the query that is an acronym search expands gets its
expansion appended ("qpcr (qPCR, quantitative polymerase chain reaction)");
BM25 sees the query as typed. Which acronyms those are is judged once for the
whole site, apart from the cards that propose them (see pipeline.acronyms): a
wrong expansion pulls the dense side toward another field ("sec filings"
toward the Super Elongation Complex) with nothing to tell the searcher why,
while a missing one costs little, since BM25 still matches the acronym as
typed and the searcher can type the expansion.

An empty query browses every project matching the filters in a fixed order.
Grants (SURG 2007-2024, AY URG 2006-2014) and the posters (2003-2026) cover
different years, so a single newest-first list would open on two years of posters alone. Instead,
grants (by latest grant year) and projects without a grant (by latest Expo
or Symposium year, or for a thesis or paper alone its year) are each sorted newest first, shuffled within a year by a hash of the id, and
merged in proportion to their sizes so both run out together. Filtered to one
source, browsing is newest first by that source's year; filtered to several,
by the latest year any of them gives the project. Leopold fellowships
(2008-2026), faculty projects with no grant, run among the posters by their
latest year.

A query that names someone puts that person's projects first, ahead of the
fused ranking, when people.People.pins is confident it is a name: most people
search their own name first, and the dense side cannot read names, so fusion
alone often ranks another student who shares a first name above them. Pinned
projects are ordered by how well the name matched, then, if the query has
other words ("han liu robotics"), by the fused ranking, or else most recent
first.

Quoted phrases ("spectral geometry", or between curly quotes as phones type
them) keep only the projects that show each phrase: in the project's title or a
record's own, a name, an advisor line, an abstract or a fellowship's
description, as public() gives them, or a name as a record prints it where
public() gives that person another (see called), ignoring case and runs of whitespace, and
not inside a longer word at either end. The rest is ranked as usual on the
query with its quote marks dropped; a matching project the ranking leaves out,
as when the phrase is all stopwords, follows in browse order. An unclosed quote
is ignored, so a phrase being typed does not empty the results before it is
closed. The frontend finds and highlights the phrases the same way.

Disciplines (see pipeline.disciplines) narrow the results to the projects
filed under any of those chosen, as several sources keep the projects any of
them has a record of. Unlike the source and year filters they are
applied to the finished ranking, so choosing one drops results without
reordering those left. Choosing several puts first the projects filed under
all of them, then the rest, each part in the ranking's order, and the search
says how many projects each part holds (see parts): someone who chooses Music
and Mathematics may want work that is both, and most pairs of disciplines
share few projects or none, so the rest follow rather than leaving the page
empty. A query's ranking is otherwise left alone: how many of the chosen
disciplines a project is filed under says less than how well it matches.
With no query there is no such ranking, and the rest are ordered by how many
of those chosen they are filed under, the most first, and then as browsing
orders them. What is chosen is a list of choices, each a discipline or a
whole area; a project meets an area by being filed under any of its
disciplines. A search also says which disciplines to offer: those of
its first FACET_N results before any discipline is chosen, the commonest
first and, of two as common, the one met first. Choosing a discipline thus
leaves the others on offer. With no query the disciplines are counted over every
project the other filters keep, each project under its main discipline alone:
the order is then of how much work is done in each, and Area & global studies,
a second or third discipline of 545 projects and the main one of 23, does not
stand ahead of History.

A search also counts, for each source filter and each discipline, the
projects it would return with that one chosen alone of its kind and the other
filters as they are. The counts of a kind thus stay as they are while it is
chosen from, and a discipline counted zero would leave nothing.

Search ranks every project that has vectors for any query, so where the
results end is decided apart from the ranking: a query's results are the
projects whose chance of being relevant to it is at least CUTOFF, in the
ranking's order (see Index.relevance). A fixed number of results cannot fit
both "coral reefs", which about two dozen projects answer, and "biology",
which over a thousand do; a threshold on the dense score alone cannot
either, as the scores of good answers run lower for some queries than those
of wrong ones for others. The chance is a logistic of the project's dense
score, how far that falls below the best project's for the query, and the
IDF-weighted share of the query's words it holds, with weights fitted to
judged results by eval_cutoff. A pinned project is always a result, and a
quoted phrase is a cutoff of its own, so a search with one keeps every
project that shows it. The projects left out are the weaker matches, which
the search counts, and gives after the results when asked for them.

A project's similar projects are those whose document or summary vectors are
nearest any of its own; one without vectors uses a search for its title, or
without one its first abstract, and has none if it has neither.

Results carry only real data (titles, people, years, abstracts, source links),
as the project's records (see public); cards only aid ranking. The one thing
a result carries that no source prints is the disciplines the project is
filed under, which the frontend sets apart from the source tags. Index rows are
keyed by the record whose card they come from (see pipeline.projects.rows).

Usage: uv run python -m search QUERY [--source surg|ay_urg|expo|theses|nurj|leopold ...] [--years FROM TO] [--discipline ID ...] [-n 10] [--ranking] [--newest]
"""

import argparse
import bisect
import functools
import hashlib
import itertools
import json
import re
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum

import bm25s
import jellyfish
import numpy as np
import Stemmer
import torch

import corpus
import index_file
from called import name
from corpus import Corpus
from people import People, letters
from pipeline import acronyms, disciplines
from pipeline.common import english_words, fold
from pipeline.projects import (
    DIM,
    INDEX_DIR,
    INDEX_MODEL,
    rows,
    stage,
)
from pipeline.query_model import QUERY_MODEL, QUERY_MODEL_REVISION

W_DOC = 1.0
W_SKILLS = 1.0
W_QUERY = 0.6  # query-query cosines run well above query-doc ones
# The dense side's part of a fused score, and BM25's the rest; and for a
# query fused by rank, the constant its ranks are added to (see fuse, and
# eval_fuse, which sweeps them).
W_DENSE = 0.8
RRF_K = 60
# The chance a project is relevant to a query (see Index.relevance) is the
# logistic of a weighted sum: of its dense score, of how far that falls
# below the best project's, and of the share of the query's words it holds,
# each word weighted by its IDF. eval_cutoff fits the weights to judged
# results and prints them for here, for each model a query may be embedded
# with, as they score alike but not on the same scale.
RELEVANCE = {
    INDEX_MODEL: {"dense": 14.73, "gap": 8.93, "words": 2.13, "bias": -2.89},
    QUERY_MODEL: {"dense": 13.46, "gap": 9.18, "words": 2.14, "bias": -2.94},
}
CUTOFF = 0.8  # a query's results are the projects at least this likely relevant; see eval_cutoff topics
# Low term-frequency saturation: containing a query word counts for more than
# repeating it, which the cards' generated queries and concepts do a lot.
BM25_K1 = 0.5
# A query word that no project uses is read by BM25 as a word that some do
# (see Spelling.meant): one it begins, if it has MIN_BEGUN letters, or else one
# a typo away, if it has MIN_TYPO. Only words that MIN_USES projects use
# stand in for it, so that a typo in one project's text is not what another
# typo is corrected to. A word in english_words, whatever the projects
# say (pipeline.fetch_words writes it), is left as typed.
MIN_BEGUN = 4
MIN_TYPO = 6
MIN_USES = 2
WORD = re.compile(r"\b\w\w+\b")  # as bm25s splits text
FACET_N = 50  # the results a query's disciplines are counted over
BLOCK = 256  # the index rows product widens to float32 at a time, 2 MB of them
# The queries whose Scores are kept (see Index.scores): crawlers open every
# filter of a query, so most searches repeat one made minutes before, and
# each set of scores takes about 160 KB.
SCORES_KEPT = 256
QUOTE_MARKS = "\"\u201c\u201d"
QUOTED = re.compile(f"[{QUOTE_MARKS}]([^{QUOTE_MARKS}]*)[{QUOTE_MARKS}]")
# What a phrase's words must leave in any text they match, once in lower case
# (see Phrase): their runs of ASCII letters and digits, stopping at i, k and s,
# which re.IGNORECASE also matches to letters that lower() does not turn into
# them, or not into them alone (\u0130, \u0131, \u017f).
PLAIN = re.compile("[a-hjl-rt-z0-9]+")

stemmer = Stemmer.Stemmer("english")


# The record sources each source filter keeps: Expo includes its predecessor,
# the Undergraduate Research Symposium.
TAGS = {"surg": "SURG", "ay_urg": "AY URG", "expo": "Expo", "symposium": "Symposium", "theses": "Thesis", "nurj": "NURJ", "leopold": "Leopold"}
FILTERS = {"surg": ("surg",), "ay_urg": ("ay_urg",), "expo": ("expo", "symposium"), "theses": ("theses",), "nurj": ("nurj",), "leopold": ("leopold",)}


def tokenize(texts: list[str]) -> list[list[str]]:
    return bm25s.tokenize([fold(t) for t in texts], stopwords="en", stemmer=stemmer, return_ids=False, show_progress=False)


def names(people: list[dict]) -> list[str]:
    return [f"{p['first']} {p['last']}" for p in people]


def advisor_name(a: dict) -> str:
    """An advisor as shown: their name, then any affiliation in parentheses."""
    name = f"{a['first']} {a['last']}".strip()
    return f"{name} ({a['affiliation']})" if a.get("affiliation") else name


def advisor_line(people: list[dict]) -> str:
    return ", ".join(advisor_name(a) for a in people)


def grants(p: dict) -> list[dict]:
    return [r for r in p["records"] if r["kind"] == "grant"]


def students(r: dict) -> list[dict]:
    return [x for x in r["people"] if x["role"] == "student"]


def mentors(r: dict) -> list[dict]:
    return [x for x in r["people"] if x["role"] == "advisor"]


def fellowships(p: dict) -> list[dict]:
    return [r for r in p["records"] if r["kind"] == "fellowship"]


def bm25_text(p: dict) -> str:
    parts = [p["title"]]
    # A grant's title is the project's only where no poster, thesis or paper
    # prints one (see projects.last_title), so it is added here, once.
    for g in grants(p):
        parts += [g["title"] if g["title"] != p["title"] else None, *names(students(g))]
    for e in p["entries"]:
        parts += names(e["presenters"])
    for r in p["records"]:
        if r["kind"] in ("thesis", "paper"):
            parts += [r["title"], *names(students(r)), advisor_line([a for a in r["people"] if a["role"] == "advisor"]), r["abstract"]]
    # A poster's listings repeat its title, advisor and abstract, and a grant
    # its poster's advisor; count each once.
    parts += dict.fromkeys([advisor_line(mentors(g)) for g in grants(p)] + [x for e in p["entries"] for x in (e["title"], advisor_line(e["advisors"]), e["abstract"])])
    # So do a project's fellowships, year after year, and a fellow may return.
    parts += dict.fromkeys(x for r in fellowships(p) for x in (r["title"], r["extra"].get("description"), advisor_line(mentors(r)), r["abstract"], *names(students(r))))
    for card in (c["card"] for c in p["cards"]):
        parts += card["fields"] + card["concepts"] + card["queries"]
        parts += [f"{k} {v}" for k, v in card["acronyms"].items()]
    return "\n".join(x for x in parts if x)


def years(p: dict) -> set[int]:
    return {r["year"] for r in p["records"]}


def browse_orders(projects: list[dict]) -> dict[frozenset[str], list[int]]:
    """Project positions in browse order for each set of source filters, the
    empty set being no filter; see the module docstring."""
    def newest_first(keep, year) -> list[int]:
        ids = [i for i, p in enumerate(projects) if keep(p)]
        return sorted(ids, key=lambda i: (-year(projects[i]), hashlib.sha1(projects[i]["id"].encode()).hexdigest()))

    def grant_year(p: dict) -> int:
        return max(g["year"] for g in grants(p))

    def expo_year(p: dict) -> int:
        return max((e["year"] for e in p["entries"]), default=max(years(p)))

    granted = newest_first(lambda p: grants(p), grant_year)
    expo = newest_first(lambda p: not grants(p), expo_year)
    order, g, e = [], 0, 0
    while g < len(granted) or e < len(expo):
        if e == len(expo) or (g < len(granted) and (g + 1) / len(granted) <= (e + 1) / len(expo)):
            order.append(granted[g])
            g += 1
        else:
            order.append(expo[e])
            e += 1
    def thesis_year(p: dict) -> int:
        return max(r["year"] for r in p["records"] if r["kind"] == "thesis")

    def paper_year(p: dict) -> int:
        return max(r["year"] for r in p["records"] if r["source"] == "nurj")

    def fellowship_year(p: dict) -> int:
        return max(r["year"] for r in fellowships(p))

    def several(sources: tuple[str, ...]) -> list[int]:
        kept = {s for f in sources for s in FILTERS[f]}
        return newest_first(
            lambda p: any(r["source"] in kept for r in p["records"]),
            lambda p: max(r["year"] for r in p["records"] if r["source"] in kept),
        )

    one = {
        "surg": several(("surg",)),
        "ay_urg": several(("ay_urg",)),
        "expo": newest_first(lambda p: p["entries"], expo_year),
        "theses": newest_first(lambda p: any(r["kind"] == "thesis" for r in p["records"]), thesis_year),
        "nurj": newest_first(lambda p: any(r["source"] == "nurj" for r in p["records"]), paper_year),
        "leopold": newest_first(fellowships, fellowship_year),
    }
    return {
        frozenset(): order,
        **{frozenset([s]): ids for s, ids in one.items()},
        **{frozenset(c): several(c) for n in range(2, len(FILTERS) + 1) for c in itertools.combinations(FILTERS, n)},
    }


def public(p: dict) -> dict:
    """What a result shows, as responses.Project describes it: real data
    and source links, nothing from the card but made_title. p is one of a
    Corpus's projects, which carry the share, disciplines, called and pdf
    fields this reads (see corpus). Disciplines come in pipeline.disciplines'
    order and records in projects.stage's. Each person has one name throughout,
    however the records write it (see called), so that the card shows one
    person once."""

    def called(people: list[dict], role: str) -> list[str]:
        return [p["called"][role][name(x)] for x in people]

    def shown(r: dict) -> dict:
        out = {k: r[k] for k in ("id", "source", "kind", "year", "title", "url")}
        people = {"students": called(students(r), "student"), "advisors": called(mentors(r), "advisor")}
        if r["kind"] == "grant":
            if r["source"] == "ay_urg":
                extra = r["extra"]
                out |= {"grant": extra["grant"], "academic_year": extra["academic_year"], "note": extra.get("venue") or extra.get("purpose")}
            return out | people
        if r["kind"] == "fellowship":
            extra = r["extra"]
            return out | people | {"academic_year": extra["academic_year"], "description": extra.get("description"), "abstract": r["abstract"], "offered": extra.get("offered", {}).get("url")}
        if r["kind"] in ("thesis", "paper"):
            extra = r["extra"] or {}
            out |= people | {"abstract": r["abstract"]}
            if r["kind"] == "thesis":
                out |= {"department": extra["department"], "academic_year": extra["academic_year"], "report": extra.get("report")}
            else:
                out["pdf"] = r.get("pdf")
                out["qa"] = extra["url_kind"].startswith("Q&A")
            return out
        listings = [
            {
                "id": e["id"],
                "title": e["title"],
                "presenters": called(e["presenters"], "student"),
                "advisors": called(e["advisors"], "advisor"),
                "abstract": e["abstract"],
                "url": f"{e['url']}#page={e['page']}" if e["page"] else e["url"],
                "page": e["page"],
                "abstract_source": e["abstract_source"],
                "pdf": e.get("pdf"),
            }
            for e in p["entries"]
            if e["record"] == r["id"]
        ]
        return out | {"listings": listings}

    return {
        "id": p["id"],
        "share": p["share"],
        "title": p["title"],
        "made_title": p["made_title"],
        "disciplines": p["disciplines"],
        "records": [shown(r) for r in sorted(p["records"], key=stage)],
    }


@dataclass(frozen=True)
class Phrase:
    """A quoted phrase of a query. pattern finds it in a text. runs are the
    parts of its words that any text it is in must hold once in lower case
    (see PLAIN), which rule out nearly every text at a fraction of the
    pattern's cost."""

    pattern: re.Pattern
    runs: tuple[str, ...]

    def within(self, texts: list[str]) -> bool:
        for text in texts:
            lower = text.lower()
            if all(run in lower for run in self.runs) and self.pattern.search(text):
                return True
        return False


def phrases(query: str) -> list[Phrase]:
    """Each quoted phrase of a query; see the module docstring."""
    found = []
    for phrase in QUOTED.findall(query):
        if words := phrase.split():
            start = r"(?<!\w)" if re.match(r"\w", words[0]) else ""
            end = r"(?!\w)" if re.search(r"\w$", words[-1]) else ""
            pattern = re.compile(start + r"\s+".join(map(re.escape, words)) + end, re.IGNORECASE)
            runs = {run for word in words for run in PLAIN.findall(word.lower())}
            found.append(Phrase(pattern, tuple(sorted(runs, key=len, reverse=True))))
    return found


def shown_text(p: dict) -> list[str]:
    """The texts of a project that a result shows and quoted phrases must
    appear in, with its people's names as the records print them too."""
    r = public(p)
    texts = [r["title"], *p["called"]["student"], *p["called"]["advisor"]]
    for x in r["records"]:
        texts += [x["title"], x.get("description"), x.get("abstract"), *x.get("students", []), ", ".join(x.get("advisors", []))]
        for e in x.get("listings", []):
            texts += [e["title"], e["abstract"], ", ".join(e["advisors"]), *e["presenters"]]
    return [t for t in texts if t]


def product(matrix: torch.Tensor, x: np.ndarray | torch.Tensor) -> np.ndarray:
    """matrix @ x, for a float16 matrix and a float32 x, in float32. The
    matrix is widened BLOCK rows at a time, into one buffer that stays in the
    processor's cache, so that it never stands in memory at twice its size.

    Multiplied by torch rather than numpy, so that the product
    and the query embedding share torch's threads. On a 4-core development
    container (Python 3.13), numpy's OpenBLAS threads kept spinning after a
    product and fought torch's for the cores, and the embedding that came
    next took three times as long. Railway's container (Python 3.12, also 4
    cores) showed no such slowdown, so there it changes nothing."""
    with torch.inference_mode():
        x = torch.from_numpy(x) if isinstance(x, np.ndarray) else x
        out = torch.empty(len(matrix), *x.shape[1:])
        wide = torch.empty(BLOCK, matrix.shape[1])
        for i in range(0, len(matrix), BLOCK):
            rows = matrix[i : i + BLOCK]
            torch.matmul(wide[: len(rows)].copy_(rows), x, out=out[i : i + BLOCK])
        return out.numpy()


def rrf(scores: np.ndarray, floor: float) -> np.ndarray:
    """Reciprocal-rank credit for each project scoring above floor."""
    hits = np.flatnonzero(scores > floor)
    order = hits[np.argsort(-scores[hits], kind="stable")]
    credit = np.zeros(len(scores))
    credit[order] = 1 / (RRF_K + np.arange(1, len(order) + 1))
    return credit


def share(scores: np.ndarray) -> np.ndarray:
    """Each score as a share of the best; a project scored at or below zero
    keeps a trace, so that it still stands last and not out, and one
    without a score has none."""
    top = scores.max()
    return np.where(np.isfinite(scores), np.clip(scores, 1e-9, None) / top, 0.0) if top > 0 else np.zeros(len(scores))


def fuse(bm25: np.ndarray, dense: np.ndarray, has_vectors: np.ndarray, named: bool) -> np.ndarray:
    """Per project, its fused score, zero for one neither side scores: by
    score, or by rank for a query that may name someone (see the module
    docstring). A project without vectors stands on its BM25 score, or rank,
    for the dense one too, so a BM25-only match is not outranked for lack of
    vectors."""
    if named:
        words, meaning = rrf(bm25, 0.0), rrf(dense, -np.inf)
        return np.where(has_vectors, words + meaning, 2 * words)
    words, meaning = np.where(bm25 > 0, share(bm25), 0.0), share(dense)
    return np.where(has_vectors, W_DENSE * meaning + (1 - W_DENSE) * words, words)


class Mode(StrEnum):
    """Which projects a search returns (see Index.search). RELEVANT: those it
    judges likely relevant (see Index.relevance), the rest counted as weaker
    matches but left out. WITH_WEAKER: those, then the weaker matches, each
    in its own ranked order. RANKING: the query's whole fused ranking, with
    no cutoff, as the evals and similar read it."""

    RELEVANT = "relevant"
    WITH_WEAKER = "with_weaker"
    RANKING = "ranking"


@dataclass(frozen=True)
class Scores:
    """What search reads of a query before any filter applies (see
    Index.scores). tokens: its BM25 tokens, each word no project uses read
    as the one it is taken for (see Spelling). meant: the query searched in
    its place (see Spelling.corrected). bm25 and dense: per project, each
    side's score, dense -inf for a project without vectors. coverage: per
    project, the share of meant's words it holds (see Index.coverage). model:
    what the query was embedded with, INDEX_MODEL or QUERY_MODEL. With
    verbatim, tokens and meant are the query's own. The arrays are
    read-only, as they are shared by every search of the query."""

    tokens: tuple[str, ...]
    meant: str
    bm25: np.ndarray
    dense: np.ndarray
    coverage: np.ndarray
    model: str


@dataclass(frozen=True)
class SearchPage:
    """One page of a search, named as the API's response names it (see
    app.search_projects). results: the projects of the page. total: how many
    the search returns at every offset. weaker: how many projects the
    filters keep that it ranks but judges unlikely to be relevant (counted
    in total only in Mode.WITH_WEAKER). disciplines: the disciplines to
    offer, the commonest among the best ranked first. counts: by "sources"
    and "disciplines", how many projects, weaker matches aside, the search
    would return with each source filter, or each discipline, chosen in
    place of those that are. filed: the parts its
    results are in, for two discipline choices or more (see parts), else
    None."""

    results: list[dict]
    total: int
    weaker: int
    disciplines: list[str]
    counts: dict[str, dict[str, int]]
    filed: dict | None


class Spelling:
    """How a query word that no project uses is read as one that some do."""

    def __init__(self, uses: dict[str, int], real: frozenset[str], vocab: set[str]) -> None:
        """uses: the words that may stand in for a query word, each with how
        many projects use it. real: English words, left as typed though no
        project uses them. vocab: BM25's tokens, the words some project uses."""
        self.uses = uses
        self.real = real
        self.vocab = vocab
        # In order, to find the words a word begins, and by length, each with
        # its letters, to find those a typo away.
        self.words = sorted(uses)
        sized = {n: [w for w in self.words if len(w) == n] for n in {len(w) for w in self.words}}
        self.sized = {n: (words, np.array([letters(w) for w in words], dtype=np.uint64)) for n, words in sized.items()}
        # A search reads each word of its query three times, and the next
        # search is often the same query filtered or a letter longer.
        self.reading = functools.lru_cache(maxsize=4096)(self.reading)

    @classmethod
    def of(cls, texts: list[str], vocab: set[str]) -> "Spelling":
        """Spelling for these texts, one a project, as BM25 indexed them."""
        uses = Counter(w for text in texts for w in set(WORD.findall(text.lower())))
        return cls({w: n for w, n in uses.items() if n >= MIN_USES and w.isalpha()}, english_words(), vocab)

    def meant(self, word: str) -> str | None:
        """The word BM25 reads for a query word that no project uses, or None
        to leave it: the commonest word it begins, since most searches are
        read while still being typed ("neuroscien"), or else the nearest
        word a typo away, the commonest of those as near ("memroy"); one
        edit for words under 8 letters and two from 8, as people.typos has
        it. A word that is English as it stands is left, though no project
        uses it: "deadline" is not "headline" misspelled."""
        if not word.isalpha() or word in self.real:
            return None
        if len(word) >= MIN_BEGUN:
            first = bisect.bisect_right(self.words, word)
            last = bisect.bisect_left(self.words, word + "\uffff")
            if first < last:
                return max(self.words[first:last], key=self.uses.get)
        if len(word) < MIN_TYPO:
            return None
        near = [(d, -self.uses[w], w) for d, w in self.near(word, 1 if len(word) < 8 else 2)]
        return min(near)[2] if near else None

    def near(self, word: str, limit: int) -> list[tuple[int, str]]:
        """The words at most limit edits (Damerau-Levenshtein) from this one,
        and at most limit letters longer or shorter, each after its distance.

        The distance is measured only to words whose ASCII letters differ
        from this one's by at most two for each edit, which leaves out no
        word within the limit. jellyfish edits a word by the character as
        read, which can be several code points but never holds two ASCII
        letters. So an insertion or a deletion changes which ASCII letters
        the word has by at most one, a substitution by at most two, the one
        it takes out and the one it puts in, and a swap by none."""
        own = np.uint64(letters(word))
        found = []
        for n in range(len(word) - limit, len(word) + limit + 1):
            if n in self.sized:
                words, has = self.sized[n]
                close = (words[i] for i in np.flatnonzero(np.bitwise_count(has ^ own) <= 2 * limit))
                found += [(d, w) for w in close if (d := jellyfish.damerau_levenshtein_distance(word, w)) <= limit]
        return found

    def reading(self, word: str) -> str:
        """A query word as BM25 reads it: the word itself, unless no project
        uses it and meant has another for it."""
        token = tokenize([word])[0]
        if not token or token[0] in self.vocab:
            return word
        return self.meant(word) or word

    def tokens(self, query: str) -> list[str]:
        """A query's BM25 tokens, with each word that no project uses read
        as the word it is taken for (see meant)."""
        return tokenize([WORD.sub(lambda m: self.reading(m[0]), fold(query).lower())])[0]

    def corrected(self, query: str) -> str:
        """The query search answers in a query's place: each word that is
        read as another has that word put for it."""

        def read(m: re.Match) -> str:
            typed = fold(m[0]).lower()
            taken = self.reading(typed)
            return m[0] if taken == typed else taken

        return WORD.sub(read, query)

    def readings(self, query: str) -> list[tuple[str, str]]:
        """The words of a query that BM25 reads as another, each with the
        word it reads, in the order typed: what the site owes a visitor
        whose word it replaced."""
        words = dict.fromkeys(WORD.findall(fold(query).lower()))
        return [(w, read) for w in words if (read := self.reading(w)) != w]


class Dense:
    """The dense side: the index's vectors, and the query model that embeds
    a query into their space. large, if it is set, embeds queries with
    INDEX_MODEL instead (query_vectors.QueryVectors), those it can."""

    large = None

    def __init__(self, corpus: Corpus, strict: bool = True) -> None:
        """strict: refuse to start when the index's rows are not exactly the
        projects' (see pipeline.projects.rows); otherwise use its rows as
        they are, matched to projects by owner."""
        self.size = len(corpus.projects)
        index_rows = [json.loads(line) for line in (INDEX_DIR / "vectors.jsonl").open()]
        expected = {row for p in corpus.projects for row in rows(p)}
        if strict and {(r["id"], r["kind"], r["text"]) for r in index_rows} != expected:
            raise SystemExit(f"{INDEX_DIR} does not match the cards; rerun pipeline.embed")
        owner = {c["owner"]: i for i, p in enumerate(corpus.projects) for c in p["cards"]}
        self.row_project = np.array([owner[r["id"]] for r in index_rows])
        kind = np.array([r["kind"] for r in index_rows])
        self.row_is_doc = np.isin(kind, ("doc", "summary"))
        self.row_is_skills = kind == "skills"
        self.row_is_query = kind == "query"
        # As the file holds them, float16, which rounds their lengths a little
        # off 1: lengths puts that right in what is computed from them (see
        # product, scores and nearest). The document and summary rows, which
        # pipeline.embed writes first, are what every project page compares
        # its project against (see nearest); doc_vecs shares vecs' memory.
        docs = int(self.row_is_doc.sum())
        if not self.row_is_doc[:docs].all():
            raise SystemExit(f"{INDEX_DIR} does not hold its document rows first; rerun pipeline.embed")
        self.vecs = torch.from_numpy(np.load(index_file.ensure()))
        self.lengths = np.concatenate([part.float().norm(dim=1).numpy() for part in self.vecs.split(BLOCK)])
        self.doc_vecs = self.vecs[:docs]
        self.doc_project = self.row_project[self.row_is_doc]

    @functools.cached_property
    def model(self):
        """The query model, loaded when a query is first embedded: the server
        embeds one before it takes requests (app.lifespan), and an eval whose
        queries' embeddings are kept (eval_index) never needs it. Its library
        takes seconds to import, so that waits too. A model already downloaded
        is loaded without asking the Hub about it: its revision is pinned, so
        nothing there can be newer."""
        from sentence_transformers import SentenceTransformer

        def load(local: bool) -> SentenceTransformer:
            return SentenceTransformer(QUERY_MODEL, revision=QUERY_MODEL_REVISION, trust_remote_code=True, truncate_dim=DIM, device="cpu", local_files_only=local)

        try:
            return load(local=True)
        except OSError:  # not downloaded yet, or not all of it
            return load(local=False)

    def embed(self, query: str) -> np.ndarray:
        return self.model.encode_query(query, normalize_embeddings=True)

    def ready(self, query: str) -> bool:
        """Get the query's embedding, if INDEX_MODEL is to make it, for
        scores and embedder to find; False when it can't be had now but may be
        later, so that nothing made without it should be kept."""
        return self.large is None or self.large.ready(query)

    def embedder(self, query: str) -> str:
        """The model whose embedding of the query scores reads."""
        return INDEX_MODEL if self.large is not None and self.large.kept(query) is not None else QUERY_MODEL

    def scores(self, query: str) -> np.ndarray:
        """Per project, its dense score for the query; -inf for projects
        without vectors."""
        vector = self.large.kept(query) if self.large is not None else None
        vector = self.embed(query) if vector is None else vector
        return self.weighed(*self.best(product(self.vecs, vector) / self.lengths))

    def best(self, sims: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Per project, the best of its document and summary rows' cosines
        with a query, its skills row's, and the best of its generated
        queries'; -inf for projects without any. sims: every row's cosine."""

        def top(rows: np.ndarray) -> np.ndarray:
            out = np.full(self.size, -np.inf)
            np.maximum.at(out, self.row_project[rows], sims[rows])
            return out

        return top(self.row_is_doc), top(self.row_is_skills), top(self.row_is_query)

    def weighed(self, doc: np.ndarray, skills: np.ndarray, best_query: np.ndarray) -> np.ndarray:
        """Per project, its dense score, from what best gives."""
        return np.maximum(np.maximum(W_DOC * doc, W_SKILLS * skills), W_QUERY * best_query)

    def nearest(self, i: int) -> np.ndarray:
        """Per project, how like project i it is: the best cosine between a
        document or summary row of each; -inf for projects without one."""
        own = np.flatnonzero(self.doc_project == i)
        sims = (product(self.doc_vecs, self.doc_vecs[own].float().T) / self.lengths[own]).max(axis=1) / self.lengths[: len(self.doc_vecs)]
        best = np.full(self.size, -np.inf)
        np.maximum.at(best, self.doc_project, sims)
        return best


class Index:
    """Search over a corpus: BM25 and the dense side, fused (see the module
    docstring)."""

    def __init__(self, corpus: Corpus, dense: Dense) -> None:
        """dense: the dense side (see Dense), or anything with its ready,
        embedder, scores and nearest, such as a test's stand-in without the model."""
        self.corpus = corpus
        self.dense = dense
        projects = corpus.projects
        self.has_vectors = np.array([bool(p["cards"]) for p in projects])
        texts = [fold(bm25_text(p)) for p in projects]
        self.bm25 = bm25s.BM25(k1=BM25_K1)
        self.bm25.index(bm25s.tokenize(texts, stopwords="en", stemmer=stemmer, show_progress=False), show_progress=False)
        self.spelling = Spelling.of(texts, set(self.bm25.vocab_dict))
        self.browse_orders = {sources: np.array(ids, dtype=int) for sources, ids in browse_orders(projects).items()}
        # Every record of every project, as what search filters by: whose it
        # is, its year, and the source filters that keep it.
        records = [(i, r) for i, p in enumerate(projects) for r in p["records"]]
        self.record_project = np.array([i for i, _ in records], dtype=int)
        self.record_year = np.array([r["year"] for _, r in records], dtype=int)
        self.record_filters = {f: np.array([r["source"] in held for _, r in records], dtype=bool) for f, held in FILTERS.items()}
        self.shown = [shown_text(p) for p in projects]
        self.acronyms = acronyms.expansions()
        self.people = People(projects)
        self.kept_scores = functools.lru_cache(maxsize=SCORES_KEPT)(self.score)

    @classmethod
    def load(cls, strict: bool = True) -> "Index":
        """The index the server runs: the corpus, read from the data
        directory, and the dense side. strict: refuse
        to start when what the pipeline wrote is out of step (see corpus.load
        and Dense)."""
        c = corpus.load(strict)
        return cls(c, Dense(c, strict))

    def expand(self, query: str) -> str:
        """The query with the expansions of its acronyms appended, for the dense side."""
        return acronyms.expand(query, self.acronyms)

    def coverage(self, tokens: list[str]) -> np.ndarray:
        """Per project, the share of the query's distinct BM25 tokens it
        holds, each weighted by its IDF, so that holding "study" counts for
        little and holding "event" for more; zero when there are none."""
        size = len(self.corpus.projects)
        tokens = list(dict.fromkeys(tokens))
        if not tokens:
            return np.zeros(size)
        held = np.array([self.bm25.get_scores([t]) > 0 for t in tokens])
        df = held.sum(axis=1)
        idf = np.log(1 + (size - df + 0.5) / (df + 0.5))
        return idf @ held / idf.sum()

    def scores(self, query: str, verbatim: bool = False) -> Scores:
        """The query's Scores, which no filter changes, so that a search
        filtered another way (see search), and every eval, read the same.
        The last SCORES_KEPT queries' are kept, but for one embedded with
        QUERY_MODEL only because INDEX_MODEL could not be had (Dense.ready);
        whatever changes how a query scores (search's constants, the dense
        side) must clear them, with kept_scores.cache_clear()."""
        text = self.expand(query if verbatim else self.spelling.corrected(query))
        return (self.kept_scores if self.dense.ready(text) else self.score)(query, verbatim)

    def score(self, query: str, verbatim: bool) -> Scores:
        """What scores gives, worked out anew."""
        tokens = tokenize([query])[0] if verbatim else self.spelling.tokens(query)
        meant = query if verbatim else self.spelling.corrected(query)
        bm25 = self.bm25.get_scores(tokens) if tokens else np.zeros(len(self.corpus.projects))
        text = self.expand(meant)
        model, dense = self.dense.embedder(text), self.dense.scores(text)
        coverage = self.coverage(tokenize([meant])[0])
        for a in (bm25, dense, coverage):
            a.flags.writeable = False
        return Scores(tuple(tokens), meant, bm25, dense, coverage, model)

    def relevance(self, dense: np.ndarray, words: np.ndarray, model: str) -> np.ndarray:
        """Per project, the chance it is relevant to a query, from its dense
        scores over every project (not only those the filters keep, so that a
        filter does not change which are relevant) and its coverage of the
        query's words (see RELEVANCE and eval_cutoff), weighed as model, which
        embedded the query, needs. A project without
        vectors is relevant when it holds every word of the query."""
        scored = np.isfinite(dense)
        top = dense[scored].max()
        dense = np.where(scored, dense, top)
        weight = RELEVANCE[model]
        x = weight["dense"] * dense - weight["gap"] * (top - dense) + weight["words"] * words + weight["bias"]
        return np.where(scored, 1 / (1 + np.exp(-x)), (words >= 1 - 1e-9).astype(float))

    def similar(self, p: dict, n: int = 5) -> list[dict]:
        """The n projects most like p; see the module docstring."""
        projects = self.corpus.projects
        i = self.corpus.position[p["id"]]
        if not self.has_vectors[i]:
            query = p["title"] or next((e["abstract"] for e in p["entries"] if e["abstract"]), None)
            return [x for x in self.search(query, n=n + 1, mode=Mode.RANKING).results if x is not p][:n] if query else []
        best = self.dense.nearest(i)
        best[i] = -np.inf
        return [projects[j] for j in np.argsort(-best, kind="stable")[:n]]

    def offered(self, top: np.ndarray, main: bool = False) -> list[str]:
        """The disciplines of these projects, or with main their main ones,
        the commonest first and, of two as common, the one met first."""
        if not len(top):
            return []
        filed = self.corpus.filed[top]
        if main:
            filed = filed & (self.corpus.main[top][:, None] == np.arange(filed.shape[1]))
        counts = filed.sum(axis=0)
        return [disciplines.IDS[j] for j in np.lexsort((filed.argmax(axis=0), -counts)) if counts[j]]

    def counts(self, matches: np.ndarray, dated: np.ndarray, kept: np.ndarray, choices: tuple[tuple[int, ...], ...]) -> dict[str, dict[str, int]]:
        """SearchPage's counts. matches: the projects the query returns
        whatever the filters. dated: the records of the years chosen. kept:
        the projects that the source and year filters keep. choices: as
        parts takes them."""
        filed = self.corpus.filed
        meets = matches & np.any([filed[:, list(columns)].any(axis=1) for columns in choices], axis=0) if choices else matches
        by_source = {}
        for f, held in self.record_filters.items():
            has = np.zeros(len(matches), dtype=bool)
            has[self.record_project[held & dated]] = True
            by_source[f] = int((has & meets).sum())
        return {"sources": by_source, "disciplines": dict(zip(disciplines.IDS, filed[matches & kept].sum(axis=0).tolist()))}

    def search(
        self,
        query: str,
        sources: tuple[str, ...] = (),
        year_range: tuple[int, int] | None = None,
        n: int = 20,
        offset: int = 0,
        chosen: tuple[tuple[str, ...], ...] = (),
        mode: Mode = Mode.RELEVANT,
        newest_first: bool = False,
        verbatim: bool = False,
    ) -> SearchPage:
        """The n projects after the first offset that the search returns
        (see SearchPage, and Mode for which it returns): those matching the
        filters, ranked for the query, or in browse order when it is empty.
        A query with a phrase in quotes returns its whole ranking, as in
        Mode.RANKING, then every other project holding the phrase. With
        newest_first a query's results, and its weaker matches after them,
        are each put newest first, by the latest year of a record the
        filters keep, and in ranked order within a year; the disciplines
        offered are still those of the best ranked. Browsing is newest first
        already. With verbatim no word of the query is taken for one it may
        misspell, a project's (see Spelling) or a person's name
        (people.People.word_matches). sources is the source filters to keep,
        any of them; empty keeps every source. The sources and years keep a
        project with a record that meets both: a grant from one year and a
        paper from another is not a grant from the paper's year. chosen is
        the choices of discipline, each the ids of the disciplines that meet
        it, to keep the projects that meet any; empty keeps every project."""
        projects = self.corpus.projects
        mode = Mode(mode)  # a mode it does not know is an error, not RELEVANT
        choices = tuple(tuple(disciplines.IDS.index(d) for d in choice) for choice in chosen)

        def page(ranked: np.ndarray, offered: list[str], matches: np.ndarray, browsing: bool = False, weaker: np.ndarray = np.zeros(0, dtype=int)) -> SearchPage:
            counts = self.counts(matches, dated, keep, choices)
            if newest_first and not browsing:
                ranked, weaker = newest(ranked), newest(weaker)
            ranked, filed = parts(self.corpus.filed, choices, ranked, browsing)
            weaker = parts(self.corpus.filed, choices, weaker, browsing)[0]
            shown = ranked + weaker if mode == Mode.WITH_WEAKER else ranked
            return SearchPage([projects[i] for i in shown[offset : offset + n]], len(shown), len(weaker), offered, counts, filed)

        # The records the filters keep, and the projects with one.
        dated = np.ones(len(self.record_project), dtype=bool)
        if year_range is not None:
            dated = (year_range[0] <= self.record_year) & (self.record_year <= year_range[1])
        held = dated & np.any([self.record_filters[f] for f in sources], axis=0) if sources else dated
        keep = np.zeros(len(projects), dtype=bool)
        keep[self.record_project[held]] = True

        def newest(ids: np.ndarray) -> np.ndarray:
            latest = np.zeros(len(projects), dtype=int)
            np.maximum.at(latest, self.record_project[held], self.record_year[held])
            return ids[np.argsort(-latest[ids], kind="stable")]

        quoted = phrases(query)
        # The projects the query returns before any filter: with a phrase in
        # quotes, or nothing to rank, all that hold the phrases.
        matches = np.ones(len(projects), dtype=bool)
        if quoted:
            matches = np.array([all(q.within(texts) for q in quoted) for texts in self.shown])
            keep &= matches
            query = re.sub(f"[{QUOTE_MARKS}]", " ", query)
        if not query.strip():
            order = self.browse_orders[frozenset(sources)]
            order = order[keep[order]]
            return page(order, self.offered(order, main=True), matches, browsing=True)
        # The tokenizer drops stopwords and one-character words, which can
        # leave nothing to score ("a", "the"); the dense side still ranks.
        scores = self.scores(query, verbatim)
        bm25 = np.where(keep, scores.bm25, 0.0)
        dense = np.where(keep, scores.dense, -np.inf)
        fused = fuse(bm25, dense, self.has_vectors, self.people.may_name(query))
        # A query that names someone puts their projects first (see
        # people.People.pins): by how well the name matched, then by the
        # ranking on any other words, or, for a name alone, most recent first.
        pins, more_words = self.people.pins(query, verbatim)
        pinned = sorted(
            (i for i in map(self.corpus.position.get, pins) if keep[i]),
            key=lambda i: (-pins[projects[i]["id"]], 0 if more_words else -max(years(projects[i])), -fused[i]),
        )
        left = fused > 0
        left[pinned] = False
        ranked = np.argsort(-fused, kind="stable")
        ranked = np.concatenate([np.array(pinned, dtype=int), ranked[left[ranked]]])
        named = [self.corpus.position[i] for i in pins if i in self.corpus.position]
        if quoted:
            left = keep.copy()
            left[ranked] = False
            rest = self.browse_orders[frozenset()]
            ranked = np.concatenate([ranked, rest[left[rest]]])
        else:
            matches = np.isfinite(scores.dense) | (scores.bm25 > 0)
            matches[named] = True
        if quoted or mode == Mode.RANKING:
            return page(ranked, self.offered(ranked[:FACET_N]), matches)
        # Only the projects likely to be relevant are results, the pinned
        # always among them; the rest are weaker matches.
        relevant = self.relevance(scores.dense, scores.coverage, scores.model) >= CUTOFF
        relevant[named] = True
        weaker = ranked[~relevant[ranked]]
        ranked = ranked[relevant[ranked]]
        best = weaker if mode == Mode.WITH_WEAKER and not len(ranked) else ranked
        return page(ranked, self.offered(best[:FACET_N]), matches & relevant, weaker=weaker)

    def named(self, query: str, verbatim: bool = False) -> dict[str, list[str]]:
        """For each project search puts first because the query names someone
        (see people.People.named), the names a result shows of it that it took
        for them. Quote marks are dropped, as search drops them."""
        named = self.people.named(re.sub(f"[{QUOTE_MARKS}]", " ", query), verbatim)
        called = {id: self.corpus.projects[self.corpus.position[id]]["called"].values() for id in named}
        # Without an affiliation, which the site leaves out of a name's link.
        return {
            id: list(dict.fromkeys(re.sub(r" \([^)]*\)$", "", shown[n.strip()]) for n in printed for shown in called[id] if n.strip() in shown))
            for id, printed in named.items()
        }

    def readings(self, query: str) -> list[tuple[str, str]]:
        """The words of the query that search reads as another (see
        Spelling.readings)."""
        return self.spelling.readings(query)


def parts(filed: np.ndarray, choices: tuple[tuple[int, ...], ...], ranked: list[int] | np.ndarray, by_match: bool) -> tuple[list[int], dict | None]:
    """The projects of ranked that meet any of the choices, each the columns
    of filed (projects by disciplines) that meet it: those that meet them all
    first, then the rest, each part in ranked's order, or with by_match the
    rest by how many they meet, the most first. And, for two choices or
    more, {"of", "all", "any"}: how many choices there are, how many projects
    meet them all, and how many are the rest; None for fewer."""
    ranked = np.asarray(ranked, dtype=int)
    if not choices:
        return ranked.tolist(), None
    met = np.sum([filed[:, list(columns)].any(axis=1) for columns in choices], axis=0)[ranked]
    some = (met > 0) & (met < len(choices))
    every, rest = ranked[met == len(choices)], ranked[some]
    if by_match:
        rest = rest[np.argsort(-met[some], kind="stable")]
    return every.tolist() + rest.tolist(), {"of": len(choices), "all": len(every), "any": len(rest)} if len(choices) > 1 else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("query")
    parser.add_argument("--source", nargs="+", choices=FILTERS, default=[])
    parser.add_argument("--years", nargs=2, type=int, metavar=("FROM", "TO"))
    parser.add_argument("--discipline", nargs="+", choices=disciplines.IDS, default=[], metavar="ID")
    parser.add_argument("-n", type=int, default=10)
    parser.add_argument("--newest", action="store_true", help="put the results newest first")
    parser.add_argument("--ranking", action="store_true", help="give the query's whole ranking, the weaker matches among the rest")
    args = parser.parse_args()

    found = Index.load().search(args.query, tuple(args.source), tuple(args.years) if args.years else None, args.n, chosen=tuple((d,) for d in args.discipline), mode=Mode.RANKING if args.ranking else Mode.RELEVANT, newest_first=args.newest)
    for rank, p in enumerate(found.results, 1):
        tags = [f"{TAGS[r['source']]} {r['year']}" for r in p["records"]]
        print(f"{rank:2}. {p['title'] or '(untitled)'}  [{', '.join(tags)}]")
    print(f"{found.total} in all, {found.weaker} weaker matches left out; disciplines offered: {', '.join(found.disciplines)}")


if __name__ == "__main__":
    main()
