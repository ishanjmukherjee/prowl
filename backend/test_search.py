"""Checks of how the search orders results by the disciplines chosen (see search.parts),
fuses its two rankings (search.fuse) and reads a word no project uses (search.Index.meant).

Usage: uv run --with pytest pytest test_search.py
"""

from types import SimpleNamespace

import numpy as np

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


def reader(uses: dict[str, int], real: tuple[str, ...] = ()) -> search.Index:
    index = search.Index.__new__(search.Index)
    index.uses, index.words, index.real = uses, sorted(uses), frozenset(real)
    index.sized = {n: [w for w in index.words if len(w) == n] for n in {len(w) for w in uses}}
    return index


def test_an_unfinished_word_is_the_commonest_it_begins():
    index = reader({"neuron": 9, "neuroscience": 40, "neurosciences": 3, "memory": 50})
    assert search.Index.meant(index, "neuroscien") == "neuroscience"
    assert search.Index.meant(index, "neur") == "neuroscience"
    assert search.Index.meant(index, "neu") is None


def test_a_misspelled_word_is_the_nearest_then_the_commonest():
    index = reader({"memory": 50, "memoir": 4, "immunotherapy": 12, "migration": 30, "immigration": 20})
    assert search.Index.meant(index, "memroy") == "memory"
    assert search.Index.meant(index, "imunotherapy") == "immunotherapy"
    assert search.Index.meant(index, "imigration") == "migration"  # each one letter away
    assert search.Index.meant(index, "memry") is None  # too short to guess at
    assert search.Index.meant(index, "h2o2xyz") is None


def test_an_english_word_is_left_as_typed():
    index = reader({"headline": 9, "flourakis": 2}, real=("deadline", "flour"))
    assert search.Index.meant(index, "deadline") is None
    assert search.Index.meant(index, "flour") is None
    assert search.Index.meant(index, "deadlien") == "headline"  # the list cannot say what a misspelling was of


def test_only_a_word_no_project_uses_is_read_as_another():
    index = reader({"memory": 50, "sleep": 30})
    index.bm25 = SimpleNamespace(vocab_dict=dict.fromkeys(search.tokenize(["memory sleep"])[0]))
    assert search.Index.readings(index, "Sleep and memroy, memroy") == [("memroy", "memory")]
    assert search.Index.tokens(index, "sleep and memroy") == search.tokenize(["sleep and memory"])[0]
    assert search.Index.readings(index, "sleep and memories") == []


def test_a_corrected_word_takes_the_typed_one_s_place_and_a_finished_one_does_not():
    index = reader({"memory": 50, "sleep": 30, "evanston": 20})
    index.bm25 = SimpleNamespace(vocab_dict=dict.fromkeys(search.tokenize(["memory sleep evanston"])[0]))
    assert search.Index.corrected(index, "Sleep and Memroy in evanst") == "Sleep and memory in evanst"
