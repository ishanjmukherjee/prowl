"""Checks of what the pipeline writes as records (see pipeline.records).

Usage: uv run --with pytest pytest test_records.py
"""

from pipeline.records import not_own_advisor


def person(role: str, first: str, last: str) -> dict:
    return {"role": role, "first": first, "last": last}


def test_a_student_is_not_their_own_advisor():
    student, other = person("student", "Joshua", "Inwald"), person("advisor", "Ann", "Lee")
    assert not_own_advisor([student, person("advisor", "Joshua", "Inwald"), other]) == [student, other]


def test_an_advisor_who_shares_a_surname_stays():
    people = [person("student", "Kevin", "Zhang"), person("advisor", "Hao", "Zhang")]
    assert not_own_advisor(people) == people


def test_no_listing_names_a_student_as_their_own_advisor(index):
    def names(people):
        return {(x["first"], x["last"]) for x in people}

    assert [e["id"] for p in index.corpus.projects for e in p["entries"] if names(e["presenters"]) & names(e["advisors"])] == []
