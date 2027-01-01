"""Queries embedded with voyage-4-large, each once and for good.

The index is embedded with INDEX_MODEL (voyage-4-large), and a query embedded
with it too ranks better than one embedded with QUERY_MODEL (voyage-4-nano),
which runs on the server (docs/search.md, "The query model"). INDEX_MODEL
runs only behind Voyage's API, which bills by the token and can be slow or
down, so:

- Every text it embeds is kept in the query_vectors table of the query log's
  database (DATABASE_URL), and the last KEPT in memory. A search whose text is
  there asks Voyage nothing, whatever its filters or page, and ranks as it did
  before: a shared link shows what its sender saw, though Voyage be down.
- Only DAILY new texts are sent a day, whoever searches for them, so that a
  crawler that makes up queries can't run up a bill. The day is UTC's, and a
  restart counts what is already kept from it.
- A text that is not kept and can't be sent, as when Voyage has not answered
  within TIMEOUT or the day's count is spent, is embedded with QUERY_MODEL,
  whose space is the same. That is never kept, so the next search for it tries
  again. After a failure nothing is sent for REST seconds, so that an outage
  slows one search and not every one. The health check says so (state), as
  nothing a visitor sees does, and .github/workflows/voyage.yml watches it.

The table holds no query: a row's key is a hash of the model, DIM and the
text. Voyage is sent the text, which may name a person.

Without VOYAGE_API_KEY, as in development, every query is embedded with
QUERY_MODEL. Without a database, or while it can't be reached, what is
embedded is kept in memory alone.
"""

import hashlib
import os
import sys
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from datetime import UTC, datetime

import httpx
import numpy as np

from pipeline.projects import DIM, INDEX_MODEL

URL = "https://api.voyageai.com/v1/embeddings"
TIMEOUT = 1.0  # seconds; the slowest of 240 calls from production took 0.34
IDLE = 300  # seconds an unused connection to Voyage is kept, to spare the next search a new one
REST = 30
KEPT = 4096  # 4 KB each
DAILY = 10_000  # all of it, every day, is about 50 cents and 1.3 GB of table a month
LOCKS = 64

SCHEMA = """
CREATE TABLE IF NOT EXISTS query_vectors (
    key bytea PRIMARY KEY,
    vector bytea NOT NULL,
    at timestamptz NOT NULL DEFAULT now()
);
"""


class Voyage:
    """INDEX_MODEL behind Voyage's API, embedding one query at a time."""

    def __init__(self, key: str) -> None:
        self.client = httpx.Client(headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT, limits=httpx.Limits(keepalive_expiry=IDLE))

    def __call__(self, text: str) -> np.ndarray:
        """The text's embedding as a query, of length 1, in float16, as the
        index holds its own. Raises httpx.HTTPError or ValueError."""
        answer = self.client.post(URL, json={"model": INDEX_MODEL, "input": [text], "input_type": "query", "output_dimension": DIM})
        answer.raise_for_status()
        try:
            v = np.array(answer.json()["data"][0]["embedding"], dtype=np.float32)
        except (KeyError, IndexError, TypeError) as e:
            raise ValueError("not an embedding") from e
        if v.shape != (DIM,) or not np.isfinite(v).all() or not v.any():
            raise ValueError("not an embedding")
        return (v / np.linalg.norm(v)).astype(np.float16)


class QueryVectors:
    def __init__(self, ask: Callable[[str], np.ndarray], url: str | None) -> None:
        """ask: embeds a text, as Voyage does. url: the database's."""
        self.ask, self.url = ask, url
        self.memory: OrderedDict[bytes, np.ndarray] = OrderedDict()
        self.lock = threading.Lock()  # for memory
        self.asking = [threading.Lock() for _ in range(LOCKS)]  # so that two searches for one text send it once
        self.counting = threading.Lock()  # for the two below
        self.day, self.sent = None, 0  # the day being counted, and the texts sent in it
        self.rested = 0.0  # when Voyage may be asked again
        self.trouble: tuple[datetime, str] | None = None  # since when Voyage has only failed, and how it last did
        self.connecting = threading.Lock()  # for the two below
        self.conn = None
        self.reachable = 0.0  # when the database may be tried again

    @staticmethod
    def key(text: str) -> bytes:
        return hashlib.sha256(f"{INDEX_MODEL} {DIM} {text}".encode()).digest()

    def kept(self, text: str) -> np.ndarray | None:
        """The text's embedding, if it is in memory, where ready puts it."""
        with self.lock:
            v = self.memory.get(self.key(text))
        return None if v is None else v.astype(np.float32)

    def ready(self, text: str) -> bool:
        """Bring the text's embedding into memory, from the table or else from
        Voyage; False when neither gave it."""
        key = self.key(text)
        if self.recall(key):
            return True
        with self.asking[key[0] % LOCKS]:
            if self.recall(key):
                return True
            v = self.stored(key)
            if v is None:
                if time.monotonic() < self.rested or not self.allow():
                    return False
                try:
                    v = self.ask(text)
                except (httpx.HTTPError, ValueError) as e:
                    self.rested = time.monotonic() + REST
                    # Never the text: it is what someone searched.
                    said = f"{e.response.status_code}" if isinstance(e, httpx.HTTPStatusError) else type(e).__name__
                    self.trouble = (self.trouble[0] if self.trouble else datetime.now(UTC), said)
                    print(f"query_vectors: Voyage gave {said}; {REST} seconds without it", file=sys.stderr, flush=True)
                    return False
                self.trouble = None
                self.run("INSERT INTO query_vectors (key, vector) VALUES (%s, %s) ON CONFLICT (key) DO NOTHING", (key, v.tobytes()))
            with self.lock:
                self.memory[key] = v
                if len(self.memory) > KEPT:
                    self.memory.popitem(last=False)
        return True

    def state(self) -> str:
        """"ok", or why new texts are being embedded with QUERY_MODEL: Voyage
        has failed every time since one it last answered, or the day's limit
        is reached."""
        if self.trouble:
            since, said = self.trouble
            return f"failing since {since:%Y-%m-%d %H:%M} UTC, last with {said}"
        if self.day == datetime.now(UTC).date() and self.sent >= DAILY:
            return f"the day's {DAILY} new queries are used up"
        return "ok"

    def recall(self, key: bytes) -> bool:
        """Whether an embedding is in memory, making it the last to leave."""
        with self.lock:
            if key not in self.memory:
                return False
            self.memory.move_to_end(key)
            return True

    def stored(self, key: bytes) -> np.ndarray | None:
        rows = self.run("SELECT vector FROM query_vectors WHERE key = %s", (key,))
        return np.frombuffer(rows[0][0], dtype=np.float16) if rows else None

    def allow(self) -> bool:
        """Whether one more new text may be sent today, counting it if so."""
        today = datetime.now(UTC).date()
        with self.counting:
            if self.day != today:
                start = datetime(today.year, today.month, today.day, tzinfo=UTC)
                rows = self.run("SELECT count(*) FROM query_vectors WHERE at >= %s", (start,))
                self.day, self.sent = today, rows[0][0] if rows else 0
            if self.sent >= DAILY:
                return False
            self.sent += 1
            if self.sent == DAILY:
                print(f"query_vectors: the day's {DAILY} new texts are sent", file=sys.stderr, flush=True)
            return True

    def run(self, sql: str, params: tuple) -> list[tuple] | None:
        """What a statement returns, [] for one that returns nothing, or None
        when the database gave no answer; it is then left alone for REST
        seconds, as a search is waiting."""
        if not self.url:
            return None
        import psycopg

        with self.connecting:
            if time.monotonic() < self.reachable:
                return None
            for fresh in (self.conn is None, True):  # a connection lost while it was idle is made again
                try:
                    if self.conn is None:
                        self.conn = psycopg.connect(self.url, autocommit=True, connect_timeout=2, options="-c statement_timeout=2000", tcp_user_timeout=2000)
                        self.conn.execute(SCHEMA)
                    done = self.conn.execute(sql, params)
                    return done.fetchall() if done.description else []
                except (psycopg.Error, OSError) as e:
                    if self.conn is not None:
                        self.conn.close()
                        self.conn = None
                    if fresh:
                        self.reachable = time.monotonic() + REST
                        print(f"query_vectors: {type(e).__name__} from the database; {REST} seconds without it", file=sys.stderr, flush=True)
                        return None


def from_env() -> QueryVectors | None:
    """The server's, or None without a Voyage key."""
    key = os.environ.get("VOYAGE_API_KEY")
    return QueryVectors(Voyage(key), os.environ.get("DATABASE_URL")) if key else None
