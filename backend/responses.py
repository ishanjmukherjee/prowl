"""What /api/site/search and /api/project return, as one definition the
frontend shares, and what /api/search returns to agents (AgentResponse), which
the frontend does not use and frontend/public/llms.txt describes.

The server does not validate its responses against these models: they would
change what it sends (a field it leaves out would come back as null) and
cost every search time. test_responses checks instead that search.public
gives a Project for every project in the corpus, and that both endpoints
answer as SearchResponse and ProjectResponse.

The frontend's types are generated from these: running this module writes
their JSON Schema to frontend/src/api/schema.json, from which `npm run
types` in frontend/ writes frontend/src/api/types.ts. It also rewrites
frontend/src/result/fixtures.json, the frontend's real projects, from the
corpus. test_responses fails while either is out of date.

Usage: uv run python -m responses
"""

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel
from pydantic.json_schema import GenerateJsonSchema, models_json_schema

FRONTEND = Path(__file__).resolve().parents[1] / "frontend" / "src"
SCHEMA = FRONTEND / "api" / "schema.json"
FIXTURES = FRONTEND / "result" / "fixtures.json"


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", use_attribute_docstrings=True)


class AbstractSource(Model):
    """Where a listing's abstract is from, when the program printed none
    (Expo 2020's one project never posted online has the student's abstract
    from elsewhere)."""

    name: str
    url: str


class ListingPdf(Model):
    """A listing's poster, slides or other document from ForagerOne, which
    Prowl hosts at files.prowl.nu (Expo 2020's and 2022's)."""

    url: str
    kind: Literal["poster", "slides", "document"]


class Listing(Model):
    """A poster's listing in its program. A poster presented by several
    students may be listed once per presenter."""

    id: str
    title: str | None
    """null when the program prints none (the 2003 Symposium)."""
    presenters: list[str]
    """A project's people have one name each in all its records, also where
    these print it several ways, so that a card shows one person once."""
    advisors: list[str]
    abstract: str
    url: str
    """The program's PDF, opening at the listing's page."""
    page: int | None
    abstract_source: AbstractSource | None
    pdf: ListingPdf | None


class Record(Model):
    id: str
    year: int
    """The year of the grant, presentation or publication, or a thesis's
    graduating year."""
    title: str | None
    """As the source prints it; null where it prints none."""
    url: str
    """Where a visitor can check the record: the winners page, program,
    thesis page or PDF, or the paper's post."""


class SurgGrant(Record):
    """A SURG grant."""

    source: Literal["surg"]
    kind: Literal["grant"]
    students: list[str]
    advisors: list[str]


class AyUrgGrant(Record):
    """An academic-year grant: an Academic Year URG, a conference travel
    grant or a language grant."""

    source: Literal["ay_urg"]
    kind: Literal["grant"]
    grant: str
    """The grant's kind as its list names it ("Conference Travel Grant")."""
    academic_year: str
    """As "2019-20"."""
    note: str | None
    """The venue or purpose the list gives, if it gives one."""
    students: list[str]
    advisors: list[str]


class Presentation(Record):
    """A poster at Expo or the Symposium, with its listings."""

    source: Literal["expo", "symposium"]
    kind: Literal["presentation"]
    listings: list[Listing]


class Thesis(Record):
    """An honors thesis, as one department's list gives it."""

    source: Literal["theses"]
    kind: Literal["thesis"]
    students: list[str]
    advisors: list[str]
    abstract: str | None
    department: str
    academic_year: str
    """As "2019-20"."""
    report: str | None
    """A Computer Science thesis's technical report number."""


class Paper(Record):
    """A paper in the Northwestern Undergraduate Research Journal."""

    source: Literal["nurj"]
    kind: Literal["paper"]
    students: list[str]
    advisors: list[str]
    abstract: str | None
    pdf: str | None
    """The paper's PDF, which Prowl hosts at files.prowl.nu."""
    qa: bool
    """Whether url is a post with a Q&A with the student."""


class Fellowship(Record):
    """A year of Leopold Fellows assisting on one faculty member's project."""

    source: Literal["leopold"]
    kind: Literal["fellowship"]
    students: list[str]
    """The fellows."""
    advisors: list[str]
    """The faculty whose project it is."""
    academic_year: str
    """As "2019-20"."""
    description: str | None
    """The project as the entry describes it, where it prints no title, or
    beside one."""
    abstract: str | None
    """What the faculty member wrote in offering the project."""
    offered: str | None
    """The document the abstract is from."""


class ProjectRecord(RootModel[SurgGrant | AyUrgGrant | Presentation | Thesis | Paper | Fellowship]):
    """One source's account of a project."""


class Project(Model):
    """A project as a result shows it: real data and source links, and from
    its card only made_title."""

    id: str
    share: int
    """The number its link carries, prowl.nu/p/<share>."""
    title: str | None
    """The title its latest poster, thesis or paper prints, or for a project
    of grants alone its latest grant's; null where no source prints one."""
    made_title: str | None
    """A plain title written from its abstract where no source prints one,
    always shown as such ("Untitled Project: <made_title>")."""
    disciplines: list[str]
    """The ids of those it is filed under, the main one first."""
    records: list[ProjectRecord]
    """In the order the project went through them, earliest first."""


class SearchResult(Project):
    named: list[str]
    """The names printed on it that the query names a person by."""


class Filed(Model):
    """With two choices of discipline or more, the results come in two
    parts: the projects filed under all of them, then the rest."""

    of: int
    """How many choices there are."""
    all: int
    """How many projects are filed under all of them."""
    any: int
    """How many more are filed under some."""


class Reading(Model):
    """A word of the query that no project uses, and the word the search
    matched in its place, or would have, had it not been asked for every
    word as typed."""

    model_config = ConfigDict(populate_by_name=True)

    typed: str
    as_: str = Field(alias="as")


class Counts(Model):
    """How many projects the search would match, weaker matches aside, with
    each source filter, or each discipline, chosen in place of those that
    are."""

    sources: dict[str, int]
    disciplines: dict[str, int]


class SearchResponse(Model):
    results: list[SearchResult]
    total: int
    """How many projects match, at every offset."""
    weaker: int
    """How many more the query ranks that are unlikely to be relevant, the
    weaker matches; with all=1 they follow the matches and count in total
    too."""
    disciplines: list[str]
    """The disciplines to offer, likeliest first."""
    counts: Counts
    filed: Filed | None
    read: list[Reading]


class ProjectResponse(Model):
    project: Project
    similar: list[Project]
    """The projects most like it."""


class Brief(Model):
    """A project as an agent's search shows it (see brief)."""

    url: str
    """Its page, prowl.nu/p/<share>."""
    title: str
    """As the site shows it: "Untitled Project: ..." where no source prints
    one."""
    years: list[int]
    """Of its records, earliest first."""
    sources: list[Literal["surg", "ay_urg", "expo", "theses", "nurj", "leopold"]]
    """The source filters that keep it."""
    students: list[str]
    advisors: list[str]
    disciplines: list[str]
    """The ids of those it is filed under, the main one first."""
    excerpt: str | None
    """The start of its latest abstract."""


class AgentResponse(Model):
    total: int
    """How many projects match, at every offset."""
    results: list[Brief]


class Untitled(GenerateJsonSchema):
    """Titles models only: a titled field would be a type of its own in
    TypeScript ("type Typed = string")."""

    def field_title_should_be_set(self, schema) -> bool:
        return False


def schema() -> dict:
    """The JSON Schema of both of the site's responses, every model a definition, and
    either response as ApiResponse."""
    pairs = [(SearchResponse, "serialization"), (ProjectResponse, "serialization")]
    refs, defs = models_json_schema(pairs, schema_generator=Untitled)
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "ApiResponse",
        "anyOf": list(refs.values()),
        **defs,
    }


def schema_text() -> str:
    return json.dumps(schema(), indent=2, ensure_ascii=False) + "\n"


def fixtures_text(projects: dict[str, dict]) -> str:
    """fixtures.json holding these projects, by id, in the order given."""
    return json.dumps(projects, indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    import corpus
    import search

    SCHEMA.parent.mkdir(exist_ok=True)
    SCHEMA.write_text(schema_text())
    ids = list(json.loads(FIXTURES.read_text()))
    c = corpus.load(strict=False)
    FIXTURES.write_text(fixtures_text({id: search.public(c.projects[c.position[id]]) for id in ids}))
    print(f"wrote {SCHEMA} and {FIXTURES}; run npm run types in frontend/")


if __name__ == "__main__":
    main()
