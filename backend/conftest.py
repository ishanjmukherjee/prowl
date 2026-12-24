"""The index the tests search, built once for the whole run, as building it takes
seconds. A test must leave it as it found it."""

import pytest

import corpus
import search


@pytest.fixture(scope="session")
def index() -> search.Index:
    from test_search import StandIn

    c = corpus.load()
    return search.Index(c, StandIn(c))
