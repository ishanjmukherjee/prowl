"""The index as the evals load it: the server's, with query embeddings kept.

With VOYAGE_API_KEY set (uv run --env-file ../.env) queries are embedded with
search.INDEX_MODEL, as the site embeds them (see query_vectors), and without
it with QUERY_MODEL, which the site only falls back on: load says which on
stderr. Each has a store of its own, CACHE and LARGE_CACHE, so a run with one
leaves the other's.

An eval asks the same few hundred queries each time it runs, and embedding
them is most of what it costs. load gives the server's index with each
embedding read from CACHE, which git ignores, and embeds only the queries
not there yet, loading the query model for the first of those. A run whose
queries are all kept never loads it. load is also told the queries, so that
the index is multiplied by all their embeddings at once: it is read from
memory once for BLOCK of them, where a query at a time reads it for each.

Each text is embedded alone, though, as the site embeds a query. The model
runs in bfloat16, which rounds a batch differently: the same text embedded in
a batch and alone can be as far apart as a cosine of 0.996, so an eval that
embedded in batches would not measure the ranking the site gives.

CACHE brings itself up to date. A query it lacks is embedded and added; one
reworded is a new query. And it holds what its embeddings were made with
(MODEL): the query model and its revision, the code that loads the model and
embeds with it, and the versions of the libraries that code runs on. When any
of these changes, nothing in it is read and the next run writes it anew.
Deleting it is always safe. The index's own vectors are never kept here, so
new cards or a rebuilt index need nothing done.

What a run embedded is saved every SAVE_EVERY queries and when it exits,
beside whatever another run saved in the meantime, and it says how many.
"""

import atexit
import hashlib
import inspect
import os
import sys
import time
from collections.abc import Iterable
from importlib.metadata import version

import httpx
import numpy as np

import query_vectors
import search
from pipeline.common import DATA_DIR

CACHE = DATA_DIR / "eval" / "work" / "embeddings.npz"
LARGE_CACHE = CACHE.with_name("embeddings-large.npz")
LARGE = f"{search.INDEX_MODEL} {search.DIM}"  # what LARGE_CACHE's were made with
CODE = inspect.getsource(search.Dense.model.func) + inspect.getsource(search.Dense.embed)
MODEL = " ".join([
    search.QUERY_MODEL,
    search.QUERY_MODEL_REVISION,
    str(search.DIM),
    hashlib.sha256(CODE.encode()).hexdigest()[:16],
    *(f"{library}={version(library)}" for library in ("sentence-transformers", "transformers", "torch")),
])
SAVE_EVERY = 200
BLOCK = 64  # texts multiplied at once, whose cosines take 270 KB each


class Kept:
    """embed, answering from CACHE where it can, or from LARGE_CACHE for
    INDEX_MODEL's (large)."""

    def __init__(self, embed, large: bool = False) -> None:
        self.embed = embed
        self.cache, self.made_with = (LARGE_CACHE, LARGE) if large else (CACHE, MODEL)
        self.vectors = self.read()
        self.new: dict[str, np.ndarray] = {}
        atexit.register(self.save)

    def read(self) -> dict[str, np.ndarray]:
        if not self.cache.exists():
            return {}
        with np.load(self.cache) as z:
            return dict(zip(z["queries"].tolist(), z["vectors"])) if str(z["model"]) == self.made_with else {}

    def __call__(self, query: str) -> np.ndarray:
        if query not in self.vectors:
            self.vectors[query] = self.new[query] = self.embed(query)
            if len(self.new) >= SAVE_EVERY:
                self.save()
        return self.vectors[query]

    def save(self) -> None:
        if not self.new:
            return
        kept = self.read() | self.new
        self.cache.parent.mkdir(parents=True, exist_ok=True)
        # Written beside the store and moved over it, so that a run reading it
        # meanwhile finds it whole.
        part = self.cache.with_name(f"{self.cache.stem}.{os.getpid()}.npz")
        np.savez(part, model=self.made_with, queries=np.array(list(kept)), vectors=np.array(list(kept.values())))
        part.replace(self.cache)
        print(f"embedded {len(self.new)} new queries; {len(kept)} now kept in {self.cache}", file=sys.stderr)
        self.new = {}


class Together:
    """A dense side's scores, for texts whose cosines were worked out together
    (see prepare). Each text's best cosines are kept, and the scores made from
    them when asked, so that they follow search's weights."""

    def __init__(self, dense: search.Dense) -> None:
        self.dense = dense
        self.bests: dict[str, tuple[np.ndarray, ...]] = {}

    def prepare(self, texts: Iterable[str]) -> None:
        texts = [t for t in dict.fromkeys(texts) if t not in self.bests]
        for start in range(0, len(texts), BLOCK):
            block = texts[start : start + BLOCK]
            sims = search.product(self.dense.vecs, np.array([self.dense.embed(t) for t in block]).T)
            self.bests |= {t: self.dense.best(sims[:, j] / self.dense.lengths) for j, t in enumerate(block)}

    def __call__(self, text: str) -> np.ndarray:
        if text not in self.bests:
            self.prepare([text])
        return self.dense.weighed(*self.bests[text])


def prepare(index: search.Index, queries: Iterable[str]) -> None:
    """Work out these queries' cosines together, each query as search reads it
    now (see search.Index.scores). One left out is worked out when asked."""
    index.dense.scores.prepare(index.expand(index.spelling.corrected(q)) for q in queries)


def patient(ask, tries: int = 6):
    """ask, tried again after a wait when Voyage doesn't answer: an eval must
    not fall back on the other model, as the site does."""

    def embed(query: str) -> np.ndarray:
        for n in range(tries):
            try:
                return ask(query).astype(np.float32)
            except httpx.HTTPError as e:
                if n == tries - 1 or (isinstance(e, httpx.HTTPStatusError) and e.response.status_code in (400, 401, 403)):
                    raise
                time.sleep(2**n)

    return embed


def load(queries: Iterable[str] = (), strict: bool = True) -> search.Index:
    """search.Index.load, with the embeddings kept, prepared for the queries."""
    index = search.Index.load(strict)
    if key := os.environ.get("VOYAGE_API_KEY"):
        index.dense.embed = Kept(patient(query_vectors.Voyage(key)), large=True)
        index.dense.embedder = lambda query: search.INDEX_MODEL
    else:
        index.dense.embed = Kept(index.dense.embed)
    print(f"queries embedded with {index.dense.embedder('')}" + ("" if key else ", which the site only falls back on: set VOYAGE_API_KEY to measure what it does"), file=sys.stderr)
    index.dense.scores = Together(index.dense)
    prepare(index, queries)
    return index
