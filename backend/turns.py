"""The order in which queries the server has not seen are read.

Reading a query (search.Index.scores) takes the model a tenth of a second on
four threads, as many as a small server has processors, and results update as
a visitor types, so a few people typing at once ask for several readings at
the same moment, most of them of queries they have already typed past. Read
together, they hold each other up. So queries are read one at a time, in the
order they came, those that no one still waits for after the rest: a visit
waits only for its latest search. They are read all the same, as each search
is logged with its results (see querylog), unless MOST wait: then the oldest
of those that no one waits for is let go, unread and so not logged.

Long queries wait in a line of their own, and one is read beside whatever is
read of the others: the longest takes nine times as long to read as a few
words do, and a client that kept sending them would have everyone wait.

A search waits here without holding one of the server's threads, which are
left for pages, events and searches of queries already read. Everything
happens on the event loop, and one task does all the reading of a line for as
long as anything waits in it, so there is no lock, and no turn to hand over
or lose.
"""

import asyncio
import contextlib
import itertools
import weakref
from collections.abc import Callable

from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

LONG = 200  # characters; the longest query in data/eval has 117, and one title in a hundred over 165
OLDEST = 10  # one turn in this many goes to the query that has waited longest, wanted or not, so that none waits for ever
MOST = 500  # in a line: about a minute's reading, or four of the longest; that many hold some 5 MB


class Waiting:
    """A query to be read. wanted: the visits whose latest search it is, an
    object for each request that names no visit, and the reader once it is
    being read. done: set once it has been read, or let_go."""

    def __init__(self) -> None:
        self.wanted: set = set()
        self.done = asyncio.Event()
        self.let_go = False


class Turns:
    def __init__(self, read: Callable) -> None:
        """read: search.Index.scores, which keeps what it last gave."""
        self.read = read
        self.kept = weakref.WeakValueDictionary()  # by query, what read gave, for as long as it keeps it
        # The line of the shorter queries and that of the long ones: what
        # waits in each, by query, in the order they came, and its reader.
        self.waiting: tuple[dict[tuple[str, bool], Waiting], ...] = ({}, {})
        self.readers: list[asyncio.Task | None] = [None, None]

    async def ready(self, visit: str | None, query: str, verbatim: bool) -> None:
        """Return when a visit's query has been read, or need not be; one let
        go raises a 503. One that could not be read returns too: the search
        that asked reads it again and meets the error itself."""
        for w in itertools.chain(*(line.values() for line in self.waiting)):
            w.wanted.discard(visit)
        asked = (query, verbatim)
        if not query.strip() or asked in self.kept:
            return
        long = len(query) > LONG
        line = self.waiting[long]
        mine = line.setdefault(asked, Waiting())
        mine.wanted.add(visit or object())
        if len(line) > MOST and (past := next((a for a, w in line.items() if not w.wanted), None)):
            old = line.pop(past)
            old.let_go = True
            old.done.set()
        if self.readers[long] is None:
            self.readers[long] = asyncio.create_task(self.work(long))
        await mine.done.wait()
        if mine.let_go:
            raise HTTPException(503, "Too many searches are waiting.")

    async def work(self, long: bool) -> None:
        """Read what waits in a line until nothing does."""
        line = self.waiting[long]
        try:
            for turn in itertools.count(1):
                if not line:
                    return
                asked = next(iter(line))
                if turn % OLDEST:
                    asked = next((a for a, w in line.items() if w.wanted), asked)
                line[asked].wanted.add(self)
                with contextlib.suppress(Exception):
                    self.kept[asked] = await run_in_threadpool(self.read, *asked)
                line.pop(asked).done.set()
        finally:
            self.readers[long] = None
