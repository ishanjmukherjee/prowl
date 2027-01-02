"""What /api/search says of a project, for an agent to choose from: one flat
summary of its records, whose url leads to the rest.

The site's own search gives every record in full instead (search.public),
which on a common query runs to some 20,000 characters for 20 projects, more
than many agents read of an answer.
"""

import prerender
import search
from pipeline.projects import stage
from pipeline.records import same_person

EXCERPT_CHARS = 200
# The source filters as /llms.txt gives them: the site's, but with both kinds of
# grant as one.
SOURCES = search.TOGETHER | {f: held for f, held in search.FILTERS.items() if f not in search.TOGETHER["grants"]}


def excerpt(text: str) -> str:
    """The start of a text, cut between words at EXCERPT_CHARS."""
    text = " ".join(text.split())
    return text if len(text) <= EXCERPT_CHARS else text[:EXCERPT_CHARS].rsplit(" ", 1)[0] + "…"


def distinct(people: list[dict]) -> list[dict]:
    """These people, each once, as first named."""
    kept: list[dict] = []
    for x in people:
        if not any(same_person(x, y) or (x["first"], x["last"]) == (y["first"], y["last"]) for y in kept):
            kept.append(x)
    return kept


def brief(p: dict) -> dict:
    """A project as responses.Brief describes it. p is one of a Corpus's
    projects. Someone whom several records name is given as the earliest
    names them, and the excerpt is of the latest abstract."""
    records = sorted(p["records"], key=stage)
    students, advisors, abstracts = [], [], []
    for r in records:
        # A poster's people and abstract are its listings'.
        if r["kind"] == "presentation":
            for e in (e for e in p["entries"] if e["record"] == r["id"]):
                students += e["presenters"]
                advisors += e["advisors"]
                abstracts.append(e["abstract"])
        else:
            students += search.students(r)
            advisors += search.mentors(r)
            abstracts.append(r["abstract"] or (r.get("extra") or {}).get("description"))
    latest = next((a for a in reversed(abstracts) if a), None)
    return {
        "url": prerender.url(p["share"]),
        "title": prerender.title(p),
        "years": sorted({r["year"] for r in records}),
        "sources": [name for name, held in SOURCES.items() if any(r["source"] in held for r in records)],
        "students": search.names(distinct(students)),
        "advisors": [search.advisor_name(a) for a in distinct(advisors)],
        "disciplines": p["disciplines"],
        "excerpt": excerpt(latest) if latest else None,
    }
