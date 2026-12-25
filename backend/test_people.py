"""Checks of how typed names are matched (see people.People).

Usage: uv run --with pytest pytest test_people.py
"""

import random

import jellyfish
import pytest

import people


def person(first: str, last: str) -> dict:
    return {"id": f"{first} {last}", "title": None, "records": [{"people": [{"first": first, "last": last, "role": "student"}], "year": 2020}], "entries": [], "cards": []}


NAMES = [("Christopher", "Luey"), ("Chris", "Lee"), ("Ann", "Bradlow"), ("Katherine", "O'Connor"), ("Xinyuan (Joyce)", "Pu"), ("Oluwaseun", "Adeyemi-Oyelaran"), ("Li", "Lu"), ("Kathryn", "Connors")]


@pytest.fixture(scope="module")
def found() -> people.People:
    return people.People([person(*n) for n in NAMES])


def test_typos_are_every_name_word_within_the_limit(found):
    rng = random.Random(0)
    words = [w for w in found.words if len(w) >= people.MIN_FUZZY]
    typed = list(words)
    for w in words * 20:
        for _ in range(rng.choice((1, 2, 3))):
            i = rng.randrange(len(w))
            w = rng.choice((w[:i] + w[i + 1 :], w[:i] + rng.choice("aeiouxz0") + w[i:], w[:i] + w[i + 1 : i + 2] + w[i : i + 1] + w[i + 2 :]))
        typed.append(w)
    for q in typed:
        limit = 1 if len(q) < 8 else 2
        near = {w for w in words if jellyfish.damerau_levenshtein_distance(q, w) <= limit} if len(q) >= people.MIN_FUZZY else set()
        assert set(found.typos(q)) == near


def test_a_name_begun_or_cut_short_is_matched_as_a_nickname(found):
    assert found.word_matches("christ")["christopher"] == people.NICKNAME
    assert found.word_matches("christophers")["christopher"] == people.NICKNAME
    assert "li" not in found.word_matches("lizzy")


def test_a_name_is_pinned_whatever_was_asked_before(found):
    first = found.pins("chris luey")
    found.pins("joyce pu")
    assert found.pins("chris luey") == first
    assert set(first[0]) == {"Christopher Luey"}


def advisor(first: str, last: str, title: str | None = None) -> dict:
    return {"id": f"{first} {last}", "title": title, "records": [{"people": [{"first": first, "last": last, "role": "advisor"}], "year": 2020}], "entries": [], "cards": []}


@pytest.fixture(scope="module")
def advised() -> people.People:
    # Rice, Bass, Christian and Raman are also words of the projects' titles.
    return people.People([
        advisor("Ravi", "Allada", "Rice farming, bass fishing and a Christian group"),
        advisor("Condoleezza", "Rice"),
        advisor("Joseph", "Bass", "Clocks of the Allada lab"),
        advisor("Thomas", "Meade", "Raman spectroscopy"),
        advisor("Indira", "Raman", "Raman imaging"),
        advisor("Ann", "Ragin", "Raman scattering in Christian art"),
        advisor("Anna", "Christian"),
        advisor("Anna", "van Horn"),
        person("Marta", "Allada"),
    ])


@pytest.mark.parametrize(
    ("query", "names"),
    [
        ("professor allada", {"Ravi Allada"}),
        ("Dr. Allada", {"Ravi Allada"}),
        ("allada lab", {"Ravi Allada"}),
        ("Allada’s lab", {"Ravi Allada"}),
        ("allada group", {"Ravi Allada"}),
        ("prof van horn", {"Anna van Horn"}),
        # A surname that is also a word names someone only when introduced.
        ("rice", set()),
        ("professor rice", {"Condoleezza Rice"}),
        ("bass lab", {"Joseph Bass"}),
        ("christian group", set()),
        ("christian lab", {"Anna Christian"}),
        # The word must be beside the surname, and the surname an exact one.
        ("rice farming lab", set()),
        ("fishing lab", set()),
        ("alada lab", set()),
        ("lab", set()),
        # An advisor's surname that is no word needs nothing beside it, though a project names them.
        ("allada", {"Ravi Allada"}),
        ("allada professor", {"Ravi Allada"}),
        ("sleep in the allada flies", {"Ravi Allada"}),
        ("meade mri", set()),  # in the list of English words, as a well-known name
        ("meade lab", {"Thomas Meade"}),
        ("raman scattering", set()),  # not in it, but projects use it
        ("professor raman", {"Indira Raman"}),
        ("professor", set()),
    ],
)
def test_a_title_or_a_lab_says_a_surname_is_meant(advised, query, names):
    assert set(advised.pins(query)[0]) == names


def test_what_introduces_a_name_is_not_searched_for(advised):
    assert advised.pins("professor allada")[1] is False
    assert advised.pins("ravi allada lab")[1] is False
    assert advised.pins("allada lab circadian") == ({"Ravi Allada": people.EXACT}, True)
