"""Checks of the order in which new queries are read (see turns), alone and
in the API, where a stand-in for the model reads them.

Usage: uv run --with pytest pytest test_turns.py
"""

import asyncio
import functools
import json
import random
import threading
import time

import httpx
import pytest

import app
import querylog
import search
from test_responses import client  # noqa: F401  (a fixture)
from turns import LONG, MOST, OLDEST, Turns


LONGER = "a" * (LONG + 1)


class Kept:
    """What a reading gives, which a weak reference can be made to."""


def reading(order: list, refused: str | None = None):
    """A stand-in for search.Index.scores, which keeps the order it is asked in."""

    @functools.lru_cache(maxsize=1000)
    def read(query, verbatim):
        order.append(query)
        time.sleep(0.002)
        if query == refused:
            raise ValueError(query)
        return Kept()

    return read


async def typed(turns: Turns, *searches: tuple[str | None, str]) -> None:
    """Send searches one after another, each a visit and a query, and wait for them all."""
    sent = []
    for visit, query in searches:
        sent.append(asyncio.create_task(turns.ready(visit, query, False)))
        await asyncio.sleep(0)
    await asyncio.wait_for(asyncio.gather(*sent), 10)
    assert turns.waiting == ({}, {}) and turns.readers == [None, None]


@pytest.mark.parametrize(
    ("searches", "expected"),
    [
        # A visit's latest search keeps its place; what it typed past goes last.
        ([("a", "s"), ("a", "sl"), ("b", "jazz"), ("a", "sle"), ("c", "rna")], ["s", "jazz", "sle", "rna", "sl"]),
        # One read or browsed since leaves the one before it unwanted too.
        ([("b", "x"), ("a", "sl"), ("a", " "), ("c", "rna")], ["x", "rna", "sl"]),
        # Requests that name no visit are each wanted.
        ([(None, "x"), (None, "y"), (None, "z")], ["x", "y", "z"]),
        # A query asked for again is read once, and wanted while anyone wants it.
        ([("b", "x"), ("a", "sl"), ("c", "sl"), ("a", "sle"), ("d", "x")], ["x", "sl", "sle"]),
        # Typing back to a query wants it again, in its first place.
        ([("b", "x"), ("a", "sl"), ("a", "sle"), ("c", "rna"), ("a", "sl")], ["x", "sl", "rna", "sle"]),
        # A long query changes nothing for the others, wherever it comes.
        ([("b", "x"), ("a", LONGER), ("c", "sl"), (None, "rna"), ("c", "sle")], ["x", "rna", "sle", "sl", LONGER]),
        # One that can't be read holds nobody up.
        ([("b", "refused"), ("a", "sl"), ("c", "rna")], ["refused", "sl", "rna"]),
    ],
)
def test_the_order_queries_are_read_in(searches, expected):
    order = []
    asyncio.run(typed(Turns(reading(order, "refused")), *searches))
    assert sorted(order, key=lambda q: len(q) > LONG) == expected  # a long one may be read at any moment


def test_a_query_is_read_again_only_once_it_is_not_kept():
    order = []
    read = reading(order)

    async def ask():
        turns = Turns(read)
        await typed(turns, ("a", "sleep"))
        await typed(turns, ("b", "sleep"))
        assert order == ["sleep"]
        read.cache_clear()
        await typed(turns, ("b", "sleep"))
        assert order == ["sleep"] * 2

    asyncio.run(ask())


def test_none_waits_for_ever():
    """What was typed past and a long query are read while others that are
    wanted still wait."""
    order = []

    async def ask():
        turns = Turns(reading(order))
        past = [asyncio.create_task(turns.ready("a", q, False)) for q in ("s", "sl", "sle")]
        others = [asyncio.create_task(turns.ready(f"b{i}", f"other {i}", False)) for i in range(50)]
        long = asyncio.create_task(turns.ready("c", LONGER, False))
        await asyncio.wait_for(asyncio.gather(*past, *others, long), 10)

    asyncio.run(ask())
    assert order.index(LONGER) < len(order) - 1
    order.remove(LONGER)
    assert (order.index("sle"), order.index("s"), order.index("sl")) == (0, OLDEST - 1, 2 * OLDEST - 1)


def test_a_long_query_holds_up_only_long_ones():
    """While one is read, shorter ones are read beside it, and other long
    ones wait, one its visit has since typed past after the rest."""
    order, going = [], threading.Event()
    read = reading(order)

    def slow(query, verbatim):
        kept = read(query, verbatim)
        if len(query) > LONG:
            going.wait(10)
        return kept

    async def ask():
        turns = Turns(slow)
        long = [asyncio.create_task(turns.ready(visit, visit + LONGER, False)) for visit in "abcdefgh"]
        for i in range(30):
            await asyncio.wait_for(turns.ready("b", f"short {i}", False), 5)
        assert [q for q in order if len(q) > LONG] == ["a" + LONGER]
        going.set()
        await asyncio.wait_for(asyncio.gather(*long), 10)

    asyncio.run(ask())
    assert [q[0] for q in order if len(q) > LONG] == [*"acdefghb"]


def test_only_searches_typed_past_are_let_go():
    """However many wait, the first read and those still wanted among them."""
    order = []

    async def ask():
        turns = Turns(reading(order))
        typed = [asyncio.create_task(turns.ready("a", "typed 0", False))]
        await asyncio.sleep(0.001)
        typed += [asyncio.create_task(turns.ready("a", f"typed {i}", False)) for i in range(1, MOST + 50)]
        await asyncio.sleep(0)
        assert len(turns.waiting[False]) == MOST
        others = [asyncio.create_task(turns.ready(None, f"other {i}", False)) for i in range(MOST + 50)]
        ends = await asyncio.wait_for(asyncio.gather(*typed, return_exceptions=True), 30)
        assert await asyncio.gather(*others) == [None] * len(others)
        return [e if e is None else e.status_code for e in ends]

    ends = asyncio.run(ask())
    assert ends[0] is None and ends[-1] is None and set(ends[1:-1]) == {503}
    assert len(order) == len(set(order)) == MOST + 52


async def ask(*searches: tuple[str, str], while_waiting=None) -> list[httpx.Response]:
    """Send the API searches, a moment apart, each a visit and a query, and give their answers."""
    app.app.state.turns = Turns(app.app.state.index.scores)
    transport = httpx.ASGITransport(app=app.app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="https://prowl.nu") as http:
        sent = []
        for i, (visit, query) in enumerate(searches):
            sent.append(asyncio.create_task(http.get("/api/search", params={"q": query, "n": 20}, headers={"X-Visit": visit, "X-Seq": str(i)})))
            await asyncio.sleep(random.random() * 0.002)
        if while_waiting:
            await while_waiting(http)
        return await asyncio.wait_for(asyncio.gather(*sent), 60)


def test_every_search_of_a_crowd_is_answered(client, index, monkeypatch):  # noqa: F811
    """With so many, some come between the end of one reading and the start
    of the next, whose turn they may take away."""
    monkeypatch.setattr("turns.MOST", 1000)
    index.scores.cache_clear()
    searches = [(f"visit-{random.randrange(4):04d}", f"crowd {i}" + LONGER * (i % 5 == 0)) for i in range(800)]
    assert {r.status_code for r in asyncio.run(ask(*searches))} == {200}
    assert index.scores.cache_info().misses == len(searches)  # each read in its turn, and not again


@pytest.mark.parametrize("query", ['"coral reef" fish', 'coral" reef', '"" coral', "“coral”", "“”", '" "', "the"])
@pytest.mark.parametrize("verbatim", [False, True])
def test_a_search_finds_its_query_read(index, query, verbatim):
    index.scores.cache_clear()
    asyncio.run(Turns(index.scores).ready("a", search.unquoted(query), verbatim))
    read = index.scores.cache_info().misses
    index.search(query, verbatim=verbatim)
    assert index.scores.cache_info().misses == read == 1


def test_searches_that_wait_keep_nothing_else_waiting(client, index, monkeypatch):  # noqa: F811
    """More searches wait than the server has threads for, and one of a query
    already read and one without a query are answered."""
    index.search("repeated")
    going = threading.Event()
    scores = index.dense.scores
    monkeypatch.setattr(index.dense, "scores", lambda query: going.wait(30) and scores(query))

    async def others(http):
        app.app.state.turns.kept[("repeated", False)] = index.scores("repeated", False)
        for path in ("/api/search?q=repeated", "/api/search"):
            assert (await asyncio.wait_for(http.get(path), 5)).status_code == 200
        assert len(app.app.state.turns.waiting[False]) == 60
        going.set()

    answers = asyncio.run(ask(*((f"visit-{i:04d}", f"waits {i}") for i in range(60)), while_waiting=others))
    assert {r.status_code for r in answers} == {200}


def test_a_query_that_cannot_be_read_fails_alone(client, index, monkeypatch):  # noqa: F811
    scores = index.dense.scores
    monkeypatch.setattr(index.dense, "scores", lambda query: scores(query) if query != "breaks" else 1 / 0)
    answers = asyncio.run(ask(("visit-0001", "works"), ("visit-0002", "breaks"), ("visit-0003", "works too")))
    assert [r.status_code for r in answers] == [200, 500, 200]


def test_a_search_is_logged_at_the_time_it_came(client, monkeypatch):  # noqa: F811
    """However long it waited and whichever went before it, as analytics
    reads the order and the gaps of a visit's searches."""
    log = querylog.QueryLog()
    log.thread = threading.current_thread()  # as if it had a database
    monkeypatch.setattr(app.app.state, "log", log)
    agent = "Mozilla/5.0 (Macintosh) Safari/605.1.15"
    monkeypatch.setattr(querylog, "device", lambda _: "desktop")
    asyncio.run(ask(*(("visit-0001", "coral reefs"[:n]) for n in range(1, 12))))
    rows = [row for row, _ in log.queue.queue]
    seqs = [json.loads(row[4])["seq"] for row in rows]
    assert seqs != sorted(seqs)  # else the test shows nothing
    assert [json.loads(row[4])["seq"] for row in sorted(rows)] == list(range(11))
