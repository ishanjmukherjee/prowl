"""The index as the evals load it: the server's, with query embeddings kept.

An eval asks the same few hundred queries each time it runs, and embedding
them is most of what it costs. load gives the server's index with each
embedding read from CACHE, which git ignores, and embeds only the queries
not there yet, loading the query model for the first of those. A run whose
queries are all kept never loads it.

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
from importlib.metadata import version

import numpy as np

import search
from pipeline.common import DATA_DIR

CACHE = DATA_DIR / "eval" / "work" / "embeddings.npz"
CODE = inspect.getsource(search.Dense.model.func) + inspect.getsource(search.Dense.embed)
MODEL = " ".join([
    search.QUERY_MODEL,
    search.QUERY_MODEL_REVISION,
    str(search.DIM),
    hashlib.sha256(CODE.encode()).hexdigest()[:16],
    *(f"{library}={version(library)}" for library in ("sentence-transformers", "transformers", "torch")),
])
SAVE_EVERY = 200


class Kept:
    """embed, answering from CACHE where it can."""

    def __init__(self, embed) -> None:
        self.embed = embed
        self.vectors = self.read()
        self.new: dict[str, np.ndarray] = {}
        atexit.register(self.save)

    @staticmethod
    def read() -> dict[str, np.ndarray]:
        if not CACHE.exists():
            return {}
        with np.load(CACHE) as z:
            return dict(zip(z["queries"].tolist(), z["vectors"])) if str(z["model"]) == MODEL else {}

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
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        # Written beside CACHE and moved over it, so that a run reading it
        # meanwhile finds it whole.
        part = CACHE.with_name(f"{CACHE.stem}.{os.getpid()}.npz")
        np.savez(part, model=MODEL, queries=np.array(list(kept)), vectors=np.array(list(kept.values())))
        part.replace(CACHE)
        print(f"embedded {len(self.new)} new queries; {len(kept)} now kept in {CACHE}", file=sys.stderr)
        self.new = {}


def load(strict: bool = True) -> search.Index:
    """search.Index.load, with the embeddings kept."""
    index = search.Index.load(strict)
    index.dense.embed = Kept(index.dense.embed)
    return index
