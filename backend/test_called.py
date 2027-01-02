"""Checks which names of a project are taken for one person's (see called), and
that search marks and finds people by the names it shows.

Usage: uv run --with pytest pytest test_called.py
"""

from collections import Counter

import called
import search


def project(*papers: tuple[list[dict], list[dict]]) -> dict:
    """A project of papers a year apart, each with its students and advisors."""
    people = [[x | {"role": "student"} for x in s] + [x | {"role": "advisor"} for x in a] for s, a in papers]
    return {"records": [{"id": str(i), "source": "nurj", "kind": "paper", "year": 2000 + i, "people": xs} for i, xs in enumerate(people)], "entries": []}


def person(first: str, last: str, **more: str) -> dict:
    return {"first": first, "last": last} | more


def shown(p: dict, role: str, used: Counter | None = None) -> list[str]:
    return list(called.called(p, used or called.uses([p]))[role].values())


def advised(*advisors: dict) -> dict:
    return project(*(([], [a]) for a in advisors))


def test_one_advisor_has_one_name():
    for a, b in [(("Kevin", "Lynch"), ("Kevin M.", "Lynch")), (("Rick", "Morimoto"), ("Richard", "Morimoto")), (("Yael", "Wolinksy"), ("Yael", "Wolinsky"))]:
        assert len(set(shown(advised(person(*a), person(*b)), "advisor"))) == 1


def test_students_need_more_than_a_surname():
    def students(a, b):
        return len(set(shown(project(([person(*a)], []), ([person(*b)], [])), "student")))

    assert students(("Joyce", "Pu"), ("Xinyuan (Joyce)", "Pu")) == 1
    assert students(("Cristina", "Thomas"), ("Jessina", "Thomas")) == 2


def test_two_people_named_side_by_side_stay_two():
    p = project(([], [person("Ann", "Lee"), person("Anne", "Lee")]), ([], [person("Ann", "Lee")]))
    assert set(shown(p, "advisor")) == {"Ann Lee", "Anne Lee"}


def test_the_name_most_printed_is_shown_and_never_a_surname_alone():
    used = Counter({("advisor", "Yael Wolinsky"): 4, ("advisor", "Yael Wolinksy"): 1})
    assert set(shown(advised(person("Yael", "Wolinksy"), person("Yael", "Wolinsky")), "advisor", used)) == {"Yael Wolinsky"}
    used = Counter({("advisor", "Chen"): 9, ("advisor", "Anthony Chen"): 1})
    assert set(shown(advised(person("", "Chen"), person("Anthony", "Chen")), "advisor", used)) == {"Anthony Chen"}


def test_an_affiliation_any_listing_gives_is_shown():
    p = advised(person("Mette", "Baran"), person("Mette", "Baran", affiliation="Cardinal Stritch University"))
    assert shown(p, "advisor") == ["Mette Baran (Cardinal Stritch University)"]


def test_a_name_shown_otherwise_than_printed_is_marked_and_found(index):
    p = next(p for p in index.corpus.projects if "Rick Morimoto" in p["called"]["advisor"])
    assert p["called"]["advisor"]["Rick Morimoto"] == "Richard Morimoto"
    assert index.named("Rick Morimoto")[p["id"]] == ["Richard Morimoto"]
    assert all(q.within(search.shown_text(p)) for q in search.phrases('"Rick Morimoto"'))
