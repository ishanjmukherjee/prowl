"""Checks of what the pipeline writes as records (see pipeline.records).

Usage: uv run --with pytest pytest test_records.py
"""

import json

import pytest

from pipeline import records
from pipeline.parse_expo import assign_ids, entry, split_people
from pipeline.records import fold_listings, not_own_advisor
from pipeline.scrape_surg import group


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


@pytest.fixture
def written(tmp_path, monkeypatch):
    """Write SURG records to a temporary directory, under the given overrides."""
    monkeypatch.setattr(records, "RECORDS_DIR", tmp_path)
    monkeypatch.setattr(records, "OVERRIDES", tmp_path / "overrides.jsonl")

    def write(*recs: dict, overrides: list[dict] = ()) -> list[dict]:
        records.OVERRIDES.write_text("".join(json.dumps({"file": "records/surg.jsonl", **o}) + "\n" for o in overrides))
        return records.write("surg", list(recs))

    return write


def grant(id: str, *people: dict) -> dict:
    return records.record(id, "surg", "grant", 2016, "A Title", list(people), None, "https://example.com")


def test_an_own_advisor_left_out_is_flagged_with_who_else_has_the_name(written, capsys):
    wei = person("advisor", "Wei", "Zhang")
    written(grant("surg-2016-002", person("student", "Ann", "Lee"), wei))
    capsys.readouterr()
    (r,) = written(grant("surg-2016-001", person("student", "Wei", "Zhang"), wei, person("advisor", "Hao", "Li")))
    assert r["people"] == [person("student", "Wei", "Zhang"), person("advisor", "Hao", "Li")]
    out = capsys.readouterr().out
    assert "check: surg-2016-001: left out advisor Wei Zhang" in out
    assert "naming an advisor Wei Zhang: 1;" in out and "other advisors: Hao Li" in out


def test_an_override_puts_back_an_advisor_who_shares_the_students_name(written):
    people = [person("student", "Wei", "Zhang"), person("advisor", "Wei", "Zhang")]
    (r,) = written(grant("surg-2016-001", *people), overrides=[{"id": "surg-2016-001", "patch": {"people": people}}])
    assert r["people"] == people


def test_nothing_is_flagged_where_no_rule_applies(written, capsys):
    written(grant("surg-2016-001", person("student", "Kevin", "Zhang"), person("advisor", "Hao", "Zhang")))
    assert "check:" not in capsys.readouterr().out


def listing(id: str, advisor: str, abstract: str) -> dict:
    return {"id": id, "year": 2016, "presenters": [{"first": "Ann", "last": "Lee"}], "advisor": advisor, "title": "A Title", "abstract": abstract, "page": 1, "source": "https://example.com"}


def test_listings_joined_on_a_judgment_are_flagged(capsys):
    same = "one two three four five six"
    fold_listings("expo", [listing("expo-2016-001", "Wei X. Zhang", same), listing("expo-2016-002", "Wei Zhang", same)])
    assert "took advisors Wei X. Zhang and Wei Zhang for one person" in capsys.readouterr().out
    fold_listings("expo", [listing("expo-2016-001", "Hao Li", same), listing("expo-2016-002", "Hao Li", "seven eight nine ten eleven")])
    assert "one poster with expo-2016-002, though their abstracts differ" in capsys.readouterr().out
    fold_listings("expo", [listing("expo-2016-001", "Hao Li", same), listing("expo-2016-002", "Hao Li", same)])
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("names, kept", [
    (["Jessica J.", "Jessica S."], ["Jessica J.", "Jessica S."]),
    (["Jessica J.", "Jessica S.", "Jessica S."], ["Jessica J.", "Jessica S."]),
    (["Claudia M.", "Claudia"], ["Claudia M."]),
    (["Claudia M.", "Claudia Marie"], ["Claudia M."]),
    (["Xinyuan (Joyce)", "Xinyuan L."], ["Xinyuan (Joyce)"]),
])
def test_people_whose_middle_names_conflict_are_not_one(names, kept):
    e = listing("expo-2016-001", "Hao Li", "one two three four") | {"presenters": [{"first": n, "last": "Lee"} for n in names]}
    (r,) = fold_listings("expo", [e])
    assert [p["first"] for p in r["people"] if p["role"] == "student"] == kept


def test_what_the_expo_parser_leaves_out_is_flagged(capsys):
    assert len(split_people("Ann Lee, Madonna\nwith\nBo Li", last_first=False)) == 2
    assert capsys.readouterr().out.count("left out") == 1  # not "with"
    split_people("Ann Lee and Madonna", last_first=False)
    assert "left out 'Madonna'" in capsys.readouterr().out
    assert len(split_people("Lee, Ann; Madonna", last_first=True)) == 1
    assert "left out 'Madonna'" in capsys.readouterr().out
    assert entry([{"first": "Ann", "last": "Lee"}], None, "A Title", "", 11) is None
    assert "check: page 12: left out a listing without abstract: 'Ann Lee', 'A Title'" in capsys.readouterr().out
    was = {"id": "expo-2016-001", "year": 2016, "title": "Gone", "presenters": [{"first": "Ann", "last": "Lee"}], "page": 1}
    assign_ids(2016, [], [was])
    assert "check: expo-2016-001: no longer listed: Ann Lee, 'Gone'" in capsys.readouterr().out


def test_students_joined_by_title_under_different_advisors_are_flagged(capsys):
    def row(first: str, *advisors: str) -> dict:
        return {"student": {"first": first, "last": "Lee"}, "title": "A Title", "advisors": [{"name": a, "department": None} for a in advisors], "field": None}

    assert len(group(2016, [row("Ann", "Hao Li"), row("Bo", "Hao Li"), row("Cy")])) == 1
    assert capsys.readouterr().out == ""
    group(2016, [row("Ann", "Hao Li"), row("Bo", "Wei Zhang")])
    assert "check: surg-2016-001: Bo Lee (advisor Wei Zhang) joined by title" in capsys.readouterr().out
