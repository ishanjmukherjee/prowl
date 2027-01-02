"""The one name each person on a project goes by on its card.

A project's records write one person several ways: "Kevin Lynch" on a poster
and "Kevin M. Lynch" on its paper, "Rick" and "Richard Morimoto", "Wolinksy"
for Wolinsky. Shown as printed, they read as different people, and a card
would give an advisor twice. called finds which of a project's names are one
person's and picks the one to show.

Two names of a project are one person's when they have a surname part in
common and a given name ("Joyce Pu" and "Xinyuan (Joyce) Pu"), or a given
name and surnames a slip apart. Two advisors need only the surname. That is
looser than would do across projects: among the projects of January 2027 it
took no two people for one. Names that one listing gives side by side are
different people's whatever they look like.
"""

from collections import Counter
from collections.abc import Iterator
from difflib import SequenceMatcher

from pipeline.projects import stage
from pipeline.records import first_match, same_person, surname_parts, tokens

# Surname similarity at which two are one misspelled: "Chang" and "Chung".
SAME_SURNAME = 0.8


def name(x: dict) -> str:
    return f"{x['first']} {x['last']}".strip()


def listings(p: dict) -> Iterator[dict[str, list[dict]]]:
    """The people each of a project's records or listings names, by role,
    earliest first."""
    for r in sorted(p["records"], key=stage):
        if r["kind"] == "presentation":
            yield from ({"student": e["presenters"], "advisor": e["advisors"]} for e in p["entries"] if e["record"] == r["id"])
        else:
            yield {role: [x for x in r["people"] if x["role"] == role] for role in ("student", "advisor")}


def uses(projects: list[dict]) -> Counter[tuple[str, str]]:
    """How many listings print each name in each role."""
    return Counter((role, name(x)) for p in projects for found in listings(p) for role, people in found.items() for x in people)


def one_person(a: dict, b: dict, role: str) -> bool:
    """Whether two people of one project, in one role, are the same."""
    if same_person(a, b):
        return True
    surname = bool(surname_parts(a["last"]) & surname_parts(b["last"]))
    if surname and role == "advisor":
        return True
    given = any(first_match(x, y) for x in tokens(a["first"]) for y in tokens(b["first"]) if len(x) > 1 and len(y) > 1)
    return given and (surname or SequenceMatcher(None, a["last"].casefold(), b["last"].casefold()).ratio() >= SAME_SURNAME)


def called(p: dict, used: Counter[tuple[str, str]]) -> dict[str, dict[str, str]]:
    """For each role, the name to show for each name a project's records
    print: of those that are one person's, one with a given name, then the one
    most listings of any project print (used, from uses), which a slip seldom
    is, then the earliest. An affiliation that any of an advisor's listings
    gives follows in parentheses."""
    out: dict[str, dict[str, str]] = {}
    for role in ("student", "advisor"):
        found = [x[role] for x in listings(p)]
        beside = {(name(a), name(b)) for people in found for a in people for b in people}
        persons: list[dict[str, dict]] = []  # each person's names, with who they name
        for x in (x for people in found for x in people):
            n = name(x)
            person = next((q for q in persons if n in q), None) or next(
                (q for q in persons if any(one_person(x, y, role) for y in q.values()) and not any((n, m) in beside for m in q)), None
            )
            if person is None:
                persons.append(person := {})
            if not person.get(n, {}).get("affiliation"):
                person[n] = x
        out[role] = {}
        for person in persons:
            shown = max(person, key=lambda n: (bool(person[n]["first"].strip()), used[role, n]))
            affiliation = next((x["affiliation"] for x in person.values() if x.get("affiliation")), None)
            out[role] |= dict.fromkeys(person, f"{shown} ({affiliation})" if affiliation else shown)
    return out
