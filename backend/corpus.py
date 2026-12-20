"""The projects the site serves, with what the server adds to them, read once.

pipeline.projects.load_projects gives the projects as the pipeline writes
them. load adds what the site shows of each beyond that, in place:

- each record's pdf: a NURJ paper's PDF, or an MMSS thesis's paper, as
  files.prowl.nu serves it (see pipeline.nurj_pdfs and pipeline.mmss_pdfs),
  or None. An MMSS thesis without one links the library, labelled as having
  no paper, so every paper the library has must be hosted.
- each Expo listing's pdf: its ForagerOne poster as files.prowl.nu serves it
  (see pipeline.expo_pdfs), for the years it hosts, as {url, kind} (a
  poster, slides or a document), or None.
- the project's share: the number its link carries (see pipeline.share_ids).
- the project's disciplines: the ids it is filed under, the main one first
  (see pipeline.disciplines).

search.public and everything that shows a project read these, so they take
a Corpus's projects, never load_projects' own.
"""

import json
from dataclasses import dataclass

import numpy as np

from pipeline import disciplines, share_ids
from pipeline.common import DATA_DIR
from pipeline.projects import load_projects


@dataclass(frozen=True)
class Corpus:
    """projects: every project, with the fields load adds. position: a
    project's index in projects, by its id. by_number: a project's index, by
    any number that leads to it (every record and listing of a project has
    one). filed[i, j]: project i is filed under discipline j of
    disciplines.IDS. main[i]: the j of its main discipline, or -1 when it has
    none."""

    projects: list[dict]
    position: dict[str, int]
    by_number: dict[int, int]
    filed: np.ndarray
    main: np.ndarray

    def project(self, number: int) -> dict | None:
        """The project a share number leads to, if any."""
        i = self.by_number.get(number)
        return None if i is None else self.projects[i]


def load(strict: bool = True) -> Corpus:
    """The projects with what the site shows of them (see the module
    docstring). strict: refuse to start when a PDF the site should host is
    not hosted, or a project is not filed under disciplines."""
    projects = load_projects()
    pdfs = {r["work"]: r["url"] for r in map(json.loads, (DATA_DIR / "nurj_pdfs.jsonl").open()) if r.get("lead")}
    papers = {r["source"]: r["url"] for r in map(json.loads, (DATA_DIR / "mmss_pdfs.jsonl").open())}
    posters = {r["forager_id"]: r for r in map(json.loads, (DATA_DIR / "expo_pdfs.jsonl").open())}
    hosted = {r["year"] for r in posters.values()}
    for p in projects:
        for r in p["records"]:
            if r["source"] == "nurj":
                r["pdf"] = pdfs.get(r["id"])
            elif r["kind"] == "thesis" and (r["extra"] or {}).get("paper"):
                r["pdf"] = papers.get(r["url"])
                if strict and not r["pdf"]:
                    raise SystemExit(f"{r['id']}'s paper is not in data/mmss_pdfs.jsonl; rerun pipeline.mmss_pdfs")
        for e in p["entries"]:
            poster = posters.get(e["forager_id"]) if e["forager_id"] else None
            if strict and e["forager_id"] and e["year"] in hosted and not poster:
                raise SystemExit(f"{e['id']}'s poster is not in data/expo_pdfs.jsonl; rerun pipeline.expo_pdfs")
            e["pdf"] = {"url": poster["url"], "kind": poster["kind"]} if poster and poster["url"] else None

    # A row is live when its id's entry still has its key; others are
    # numbers whose entry is gone (see pipeline.share_ids).
    current = sorted(share_ids.entries(), key=lambda e: e["id"])
    keys = dict(zip((e["id"] for e in current), share_ids.keys(current)))
    share = {r["id"]: r["number"] for r in share_ids.load_rows() if keys.get(r["id"]) == r["key"]}
    by_number = {}
    for i, p in enumerate(projects):
        for id in dict.fromkeys([r["id"] for r in p["records"]] + [e["id"] for e in p["entries"]]):
            if id not in share:
                raise SystemExit("data/share_ids.jsonl does not cover every record; rerun pipeline.share_ids")
            by_number[share[id]] = i
        p["share"] = share[p["id"]]

    table = disciplines.load()
    if strict and (pending := disciplines.pending(projects, table)):
        raise SystemExit(f"{len(pending)} projects are not filed under disciplines; rerun pipeline.disciplines")
    column = {d: j for j, d in enumerate(disciplines.IDS)}
    filed = np.zeros((len(projects), len(column)), dtype=bool)
    main = np.full(len(projects), -1)
    for i, p in enumerate(projects):
        p["disciplines"] = disciplines.of(p, table)
        if columns := [column[d] for d in p["disciplines"]]:
            filed[i, columns] = True
            main[i] = columns[0]

    return Corpus(projects, {p["id"]: i for i, p in enumerate(projects)}, by_number, filed, main)
