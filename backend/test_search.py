"""Checks of how the search orders results by the disciplines chosen (see search.parts),
fuses its two rankings (search.fuse), reads a word no project uses (search.Spelling),
finds quoted phrases (search.shown_text) and names as words (search.bm25_text), what
each mode returns (search.Mode), and how a query is embedded (search.QueryModel).

Usage: uv run --with pytest pytest test_search.py
"""

import random
import sys
import threading
import time
import zlib

import jellyfish
import numpy as np
import pytest
from huggingface_hub import try_to_load_from_cache

import corpus
import search

# Five projects by three disciplines: music, mathematics, history.
FILED = np.array(
    [
        [1, 0, 0],  # 0: music
        [1, 1, 0],  # 1: music and mathematics
        [0, 0, 1],  # 2: history
        [1, 1, 1],  # 3: all three
        [0, 1, 0],  # 4: mathematics
    ],
    dtype=bool,
)
RANKED = [0, 1, 2, 3, 4]


def test_no_choice_keeps_the_ranking():
    assert search.parts(FILED, (), RANKED, False) == (RANKED, None)


def test_one_choice_only_narrows():
    assert search.parts(FILED, ((0,),), RANKED, False) == ([0, 1, 3], None)


def test_two_choices_put_both_first_then_either():
    assert search.parts(FILED, ((0,), (1,)), RANKED, False) == ([1, 3, 0, 4], {"of": 2, "all": 2, "any": 2})


def test_none_under_all_is_still_told():
    filed = FILED[[0, 2, 4]]
    assert search.parts(filed, ((0,), (2,)), [0, 1, 2], False) == ([0, 1], {"of": 2, "all": 0, "any": 2})
    assert search.parts(filed, ((0,), (2,)), [], False) == ([], {"of": 2, "all": 0, "any": 0})


def test_a_querys_ranking_orders_the_rest():
    # Project 1 is filed under two of the three and stays where the ranking put it.
    assert search.parts(FILED, ((0,), (1,), (2,)), RANKED, False) == ([3, 0, 1, 2, 4], {"of": 3, "all": 1, "any": 4})


def test_without_a_query_the_rest_are_by_how_many_they_meet():
    assert search.parts(FILED, ((0,), (1,), (2,)), RANKED, True) == ([3, 1, 0, 2, 4], {"of": 3, "all": 1, "any": 4})
    assert search.parts(FILED, ((0,), (1,), (2,)), [4, 2, 0, 1, 3], True)[0] == [3, 1, 4, 2, 0]


def test_an_area_is_met_by_any_of_its_disciplines():
    # Music or mathematics as one choice, with history as another.
    assert search.parts(FILED, ((0, 1), (2,)), RANKED, False) == ([3, 0, 1, 2, 4], {"of": 2, "all": 1, "any": 4})


HAS = np.array([True, True, True, False])


def test_by_score_the_dense_side_weighs_more():
    # 0 is the best match on words alone, 1 on meaning alone.
    fused = search.fuse(np.array([4.0, 0.0, 2.0, 0.0]), np.array([0.2, 0.8, 0.4, -np.inf]), HAS, False)
    assert list(np.argsort(-fused)) == [1, 2, 0, 3]
    assert fused[3] == 0


def test_by_rank_each_side_has_the_same_say():
    fused = search.fuse(np.array([4.0, 0.0, 2.0, 0.0]), np.array([0.2, 0.8, 0.4, -np.inf]), HAS, True)
    assert fused[0] > fused[2] > fused[1] > fused[3] == 0


def test_a_project_without_vectors_stands_on_its_words():
    for named in (False, True):
        fused = search.fuse(np.array([1.0, 0.0, 0.0, 4.0]), np.array([0.9, 0.5, 0.1, -np.inf]), HAS, named)
        assert int(np.argmax(fused)) == 3


def test_a_project_the_filters_drop_has_no_score():
    # Dropped projects come with no dense score and a BM25 score of zero.
    fused = search.fuse(np.array([0.0, 3.0, 0.0, 0.0]), np.array([-np.inf, 0.6, 0.0, -np.inf]), HAS, False)
    assert fused[0] == 0 and fused[3] == 0 and fused[1] > fused[2] > 0


def reader(uses: dict[str, int], real: tuple[str, ...] = (), vocab: str = "") -> search.Spelling:
    """A Spelling over these word counts; vocab is text whose BM25 tokens
    some project uses."""
    return search.Spelling(uses, frozenset(real), set(search.tokenize([vocab])[0]) if vocab else set())


def test_an_unfinished_word_is_the_commonest_it_begins():
    spelling = reader({"neuron": 9, "neuroscience": 40, "neurosciences": 3, "memory": 50})
    assert spelling.meant("neuroscien") == "neuroscience"
    assert spelling.meant("neur") == "neuroscience"
    assert spelling.meant("neu") is None


def test_a_misspelled_word_is_the_nearest_then_the_commonest():
    spelling = reader({"memory": 50, "memoir": 4, "immunotherapy": 12, "migration": 30, "immigration": 20})
    assert spelling.meant("memroy") == "memory"
    assert spelling.meant("imunotherapy") == "immunotherapy"
    assert spelling.meant("imigration") == "migration"  # each one letter away
    assert spelling.meant("memry") is None  # too short to guess at
    assert spelling.meant("h2o2xyz") is None


def misspelled(word: str, edits: int, rng: random.Random) -> str:
    """The word with this many letters put in, left out, replaced or swapped with the next."""
    for _ in range(edits):
        i, c = rng.randrange(len(word)), rng.choice("aeinorstxzéß")
        word = rng.choice((word[:i] + c + word[i:], word[:i] + word[i + 1 :], word[:i] + c + word[i + 1 :], word[:i] + word[i + 1 : i + 2] + word[i] + word[i + 2 :]))
    return word


def scanned(uses: dict[str, int], word: str) -> str | None:
    """The word meant for one that begins none of these, found by measuring
    its distance to every one."""
    limit = 1 if len(word) < 8 else 2
    near = [(d, -n, w) for w, n in uses.items() if abs(len(w) - len(word)) <= limit and (d := jellyfish.damerau_levenshtein_distance(word, w)) <= limit]
    return min(near)[2] if near else None


def test_a_misspelled_word_is_read_as_a_scan_of_every_word_reads_it(index):
    uses, spelling, rng = index.spelling.uses, index.spelling, random.Random(0)
    typed = [misspelled(w, 1 + k % 2, rng) for k, w in enumerate(rng.sample([w for w in spelling.words if 6 <= len(w) <= 15], 400))]
    typed = [w for w in typed if len(w) >= search.MIN_TYPO and w not in spelling.real and not any(x.startswith(w) for x in spelling.words)]
    read = [spelling.meant(w) for w in typed]
    assert read == [scanned(uses, w) for w in typed]
    assert len(typed) > 300 and sum(w is not None for w in read) > 200  # else the test shows nothing


def test_a_typo_is_found_among_letters_of_any_script():
    # The last two words have a syllable of three code points, which jellyfish
    # counts as one letter, for one of "immunotherapy"'s.
    uses = {"immunotherapy": 12, "naïveté": 3, "précédent": 5, "студенты": 4}
    spelling = reader(uses)
    for word in ("immunothreapy", "naiveté", "precedent", "студетны", "日本語研究文学史", "\u1100\u119e\u11abmmunotherapy", "xmmun\u1100\u119e\u11abtherapy"):
        assert spelling.meant(word) == scanned(uses, word)
    assert spelling.meant("xmmun\u1100\u119e\u11abtherapy") == "immunotherapy"


def test_a_spelling_with_few_words_or_none_guesses_only_among_them():
    assert reader({}).meant("memroy") is None
    assert reader({"memory": 5}).meant("memroy") == "memory"
    assert reader({"memory": 5}).meant("unreadable") is None


def test_the_distance_is_measured_only_to_words_with_near_letters(monkeypatch):
    distance, measured = jellyfish.damerau_levenshtein_distance, []
    monkeypatch.setattr(search.jellyfish, "damerau_levenshtein_distance", lambda a, b: measured.append(b) or distance(a, b))
    assert reader({"memory": 50, "zygote": 9, "charts": 7}).meant("memroy") == "memory"
    assert measured == ["memory"]


def test_only_a_word_not_yet_read_is_looked_up(monkeypatch):
    spelling = reader({"memory": 50, "sleep": 30}, vocab="memory sleep")
    looked_up = []
    monkeypatch.setattr(spelling, "meant", lambda word: looked_up.append(word) or "memory")
    for query in ("sleep and memroy", "memroy sleep"):
        spelling.tokens(query)
        assert spelling.corrected(query) == query.replace("memroy", "memory")
        assert spelling.readings(query) == [("memroy", "memory")]
    assert looked_up == ["memroy"]


def test_an_english_word_is_left_as_typed():
    spelling = reader({"headline": 9, "flourakis": 2}, real=("deadline", "flour"))
    assert spelling.meant("deadline") is None
    assert spelling.meant("flour") is None
    assert spelling.meant("deadlien") == "headline"  # the list cannot say what a misspelling was of


def test_only_a_word_no_project_uses_is_read_as_another():
    spelling = reader({"memory": 50, "sleep": 30}, vocab="memory sleep")
    assert spelling.readings("Sleep and memroy, memroy") == [("memroy", "memory")]
    assert spelling.tokens("sleep and memroy") == search.tokenize(["sleep and memory"])[0]
    assert spelling.readings("sleep and memories") == []


def test_a_word_read_as_another_gives_it_its_place_in_the_query():
    spelling = reader({"memory": 50, "sleep": 30, "evanston": 20}, vocab="memory sleep evanston")
    assert spelling.corrected("Sleep and Memroy in evanst") == "Sleep and memory in evanston"


def test_a_quoted_phrase_is_found_whatever_its_case_and_letters():
    (phrase,) = search.phrases('"Kiss of DEATH"')
    assert phrase.within(["", "The \u212a\u0131\u017fS  of death"])
    assert not phrase.within(["kiss of deathly"])
    assert not phrase.within(["kiss", "of death"])
    # A phrase PLAIN takes nothing from is still looked for.
    assert search.phrases('"is"')[0].runs == ()
    assert search.phrases('"is"')[0].within(["this IS it"])


class StandIn:
    """A dense side without the model or the vectors: every project with a
    card gets a score from 0 to 0.6, fixed for each query."""

    def __init__(self, c: corpus.Corpus) -> None:
        self.has_vectors = np.array([bool(p["cards"]) for p in c.projects])

    def scores(self, query: str) -> np.ndarray:
        rng = np.random.default_rng(zlib.crc32(query.encode()))
        return np.where(self.has_vectors, rng.uniform(0, 0.6, len(self.has_vectors)), -np.inf)

    def nearest(self, i: int) -> np.ndarray:
        return self.scores(str(i))


@pytest.mark.parametrize("query", ["sleep and memory", "voting rights", "music"])
def test_the_modes_split_one_ranking(index, query):
    every = len(index.corpus.projects)
    relevant = index.search(query, n=every)
    with_weaker = index.search(query, n=every, mode=search.Mode.WITH_WEAKER)
    ranking = index.search(query, n=every, mode=search.Mode.RANKING)
    assert relevant.total and relevant.weaker  # else the test shows nothing
    # The relevant results come first, then the weaker matches; the
    # ranking holds both, and leaves none out.
    assert with_weaker.total == relevant.total + relevant.weaker == len(with_weaker.results)
    assert with_weaker.results[: relevant.total] == relevant.results
    assert {p["id"] for p in ranking.results} == {p["id"] for p in with_weaker.results}
    assert ranking.weaker == 0 and ranking.total == len(ranking.results)


def test_a_page_is_a_slice_of_the_whole(index):
    whole = index.search("sleep and memory", n=50, mode=search.Mode.WITH_WEAKER)
    page = index.search("sleep and memory", n=10, offset=20, mode=search.Mode.WITH_WEAKER)
    assert page.results == whole.results[20:30] and page.total == whole.total


def test_every_name_and_title_a_result_shows_is_found_in_quotes(index):
    missed = []
    for p, texts in zip(index.corpus.projects, index.shown, strict=True):
        for r in search.public(p)["records"]:
            for x in (r, *r.get("listings", [])):
                printed = [x["title"], *x.get("students", []), *x.get("presenters", []), *x.get("advisors", [])]
                for text in filter(None, printed):
                    if not all(q.within(texts) for q in search.phrases(f'"{text}"')):
                        missed.append((r["id"], text))
    assert missed == []


def test_every_name_a_result_shows_is_matched_as_words(index):
    missed = []
    for p in index.corpus.projects:
        held = set(search.tokenize([search.bm25_text(p)])[0])
        for r in search.public(p)["records"]:
            for x in (r, *r.get("listings", [])):
                for name in (*x.get("students", []), *x.get("presenters", []), *x.get("advisors", [])):
                    if not held.issuperset(search.tokenize([name])[0]) or index.readings(name):
                        missed.append((r["id"], name))
    assert missed == []


def test_a_mode_search_does_not_know_is_an_error(index):
    with pytest.raises(ValueError):
        index.search("music", mode="weaker")


def test_a_querys_scores_are_shared_and_read_only(index):
    # Searches filtered differently read one set of scores (see Index.scores).
    first = index.scores("sleep and memroy")
    index.search("sleep and memroy", sources=("surg",))
    assert index.scores("sleep and memroy") is first
    assert first.meant == "sleep and memory"
    with pytest.raises(ValueError):
        first.dense[0] = 1.0


@pytest.mark.parametrize("query", ["", "sleep and memory"])
def test_the_filters_keep_a_project_with_one_record_that_meets_them_all(index, query):
    every = len(index.corpus.projects)
    sources, years = ("expo", "theses"), (2015, 2019)
    kept = {s for f in sources for s in search.FILTERS[f]}
    meeting = {p["id"]: max(y) for p in index.corpus.projects if (y := [r["year"] for r in p["records"] if r["source"] in kept and years[0] <= r["year"] <= years[1]])}
    found = index.search(query, sources, years, n=every, mode=search.Mode.RANKING).results
    assert {p["id"] for p in found} <= set(meeting) and (query or len(found) == len(meeting))
    # Newest first goes by the records the filters keep, and otherwise keeps the ranked order.
    newest = index.search(query, sources, years, n=every, mode=search.Mode.RANKING, newest_first=True).results
    if query:
        assert newest == sorted(found, key=lambda p: -meeting[p["id"]])


@pytest.fixture(scope="module")
def query_model() -> search.QueryModel:
    if not try_to_load_from_cache(search.QUERY_MODEL, "model.safetensors", revision=search.QUERY_MODEL_REVISION):
        pytest.skip("the query model is not downloaded")
    return search.QueryModel()


@pytest.mark.parametrize("query", ["", "sleep", "a longer question about how sleep helps memory", "“naïve” 睡眠と記憶?", "sleep and memory " * 100])
def test_the_traced_model_embeds_as_the_model_does(query_model, query):
    expected = query_model.model.encode_query(query, normalize_embeddings=True)
    embedded = query_model.embed(query)
    assert embedded.dtype == expected.dtype
    np.testing.assert_array_equal(embedded, expected)


def test_an_embedding_does_not_wait_on_other_python(query_model):
    # A thread running Python keeps the lock for the switch interval each
    # time the embedding asks for it back, which layer by layer is over a
    # thousand times.
    interval, done = sys.getswitchinterval(), threading.Event()

    def busy():
        while not done.is_set():
            pass

    thread = threading.Thread(target=busy)
    sys.setswitchinterval(0.02)
    thread.start()
    try:
        start = time.perf_counter()
        query_model.embed("sleep and memory")
        took = time.perf_counter() - start
    finally:
        done.set()
        thread.join()
        sys.setswitchinterval(interval)
    assert took < 5
