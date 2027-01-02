"""The records every source is parsed into, all in one shape, and their files.

A record is one source's account of one piece of work: a SURG grant, an Expo
or Symposium poster, an honors thesis, a NURJ paper, a year of a Leopold
Fellowship (fellows working on one faculty member's project). Each source's parser
writes its records to data/records/<source>.jsonl (SOURCES), one per line,
sorted by id. The stages after parsing (linking, cards, embedding, search)
read these files and no parser's own output. A record holds only what its
source prints: anything generated, such as cards, glosses or the titles of
the 2003 Symposium's untitled projects, is kept apart, keyed by record id.

A record has these fields, always in this order:

- id: "<prefix>-YYYY-NNN" ("surg-2023-014", "expo-2024-001",
  "symposium-2009-001", "econ-2026-001", "leopold-2024-001"), or
  "nurj:<lead record>" for NURJ.
  Each parser keeps its ids stable across runs; cards, glosses, links and
  share numbers refer to them.
- source: the file it is in, one of SOURCES.
- kind: "grant", "presentation", "thesis", "paper" or "fellowship".
- year: the year of the grant, presentation or publication, or a thesis's
  graduating year.
- title: as printed, or None when the source prints none (the 2003
  Symposium's program, the 2010-11 October academic-year URG post). How an
  untitled record is shown is the frontend's choice.
- people: everyone the source names, students first, in the source's order.
  Each is {role, first, last, ...}: role is "student" (an awardee, presenter,
  author or fellow) or "advisor" (a faculty advisor, sponsor, thesis advisor
  or a fellow's faculty mentor).
  first holds every given name as printed, a preferred name in parentheses
  included ("Xinyuan (Joyce)"); it is "" for someone named by surname alone.
  Then whatever the source adds: a student's school, majors, major, level,
  notes or urg, an advisor's department or affiliation.
- abstract: the abstract or description, or None. A poster listed once per
  presenter has its distinct abstracts joined (see fold_listings).
- text: the work's full text, where the source has it and its parser reads
  it (the Computer Science theses, NURJ papers and Expo 2022's ForagerOne
  posters so far), or None.
- url: where a visitor can check the record: the winners page, program or
  guide PDF, thesis page or PDF, or NURJ's own copy.
- page: the 1-based page of url the record starts on, or None.
- listings (Expo and Symposium, only for a poster listed more than once):
  each listing as the program prints it (see fold_listings).
- extra (only when the source has any): what only that source records, such
  as SURG's department headings or a thesis's department.

data/overrides.jsonl patches records as they are written (see write), so
rerunning a parser cannot erase a hand fix.
"""

import json
import re
import unicodedata
from itertools import combinations

from pipeline.common import DATA_DIR, PARTICLES, SUFFIXES, components, fold, split_name

RECORDS_DIR = DATA_DIR / "records"
SOURCES = ("surg", "ay_urg", "expo", "symposium", "theses", "nurj", "leopold")
KINDS = ("grant", "presentation", "thesis", "paper", "fellowship")
ROLES = ("student", "advisor")
FIELDS = ("id", "source", "kind", "year", "title", "people", "abstract", "text", "url", "page", "listings", "extra")
REQUIRED = FIELDS[:10]
OVERRIDES = DATA_DIR / "overrides.jsonl"

# Word-trigram Jaccard between two abstracts at which they are one poster's.
# Listings of one poster score 0.54 and up; distinct projects stay under 0.3.
MIN_OVERLAP = 0.5
HONORIFIC = re.compile(r"^(?:dr|prof|professor)\.?\s+", re.I)
DEGREE = re.compile(r"^(?:ph\.?\s?d|m\.?d|j\.?d|m\.?s|m\.?a|m\.?b\.?a)\.?$", re.I)
# A doctorate written into a name, before or after it.
DEGREES = re.compile(r"(?:,\s*)?\b(?:Ph\.?\s?D|M\.D)\b\.?", re.I)
# An advisor list item naming an institution rather than a person.
INSTITUTION = re.compile(r"\b(?:University|College|Laborator(?:y|ies)|Bank|Hospital|Clinic|Institute|School|Center|Department|Films|Retired)\b")
ADVISOR_SEPARATOR = re.compile(r"\s*(?:,\s*and\s+|,|;|\n|&|\band\b)\s*")


def flag(where: str, what: str) -> None:
    """Print a judgment a parser made by rule that a person should look at, as
    "check: <where>: <what>". where is the record's id, or the page or title
    to find it by where it has no id yet.

    For a rule that guesses who someone is or whether two things are one, or
    that leaves out something the source prints: each time it applies, not a
    count. Not for cleaning text, for choices listed by hand in a parser, or
    for what already stops the run. A wrong judgment is corrected in
    data/overrides.jsonl, which is applied after every rule. Printed to stdout,
    so that a line stays beside the count its parser prints for that year."""
    print(f"check: {where}: {what}")


def full_name(p: dict) -> str:
    return " ".join(filter(None, (p["first"], p["last"])))


MIN_PREFIX = 3  # "Al" should not match every Alexander and Alice


def tokens(name: str) -> list[str]:
    name = unicodedata.normalize("NFKD", fold(name)).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z]+", name.casefold())


def surname_parts(last: str) -> set[str]:
    """The words of a surname that tell people apart: not its particles
    ("van", see pipeline.common.PARTICLES) or suffixes, unless it is nothing
    but particles ("Le", "Du"), and not single letters."""
    parts = [t for t in tokens(last) if t not in SUFFIXES and len(t) > 1]
    return {t for t in parts if t not in PARTICLES} or set(parts)


def first_match(a: str, b: str) -> bool:
    """Whether two first names may be one person's: the same, or one a prefix
    of the other of at least MIN_PREFIX letters (Alex / Alexander)."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    x, y = sorted((ta[0], tb[0]), key=len)
    return x == y or (len(x) >= MIN_PREFIX and y.startswith(x))


def same_person(a: dict, b: dict) -> bool:
    """Whether two {first, last} likely name one person: a shared surname part
    and first names one of which is a prefix of the other (Josh / Joshua)."""
    return bool(surname_parts(a["last"]) & surname_parts(b["last"])) and first_match(a["first"], b["first"])


def words(s: str) -> list[str]:
    if not s.isascii():
        s = unicodedata.normalize("NFKD", fold(s)).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]+", s.casefold())


def trigrams(s: str) -> set[tuple[str, ...]]:
    w = words(s)
    return {tuple(w[i : i + 3]) for i in range(len(w) - 2)}


def record(id: str, source: str, kind: str, year: int, title: str | None, people: list[dict], abstract: str | None, url: str, page: int | None = None, listings: list[dict] | None = None, extra: dict | None = None, text: str | None = None) -> dict:
    """A record with its fields in order, leaving out empty listings and extra."""
    r = {"id": id, "source": source, "kind": kind, "year": year, "title": title, "people": people, "abstract": abstract, "text": text, "url": url, "page": page}
    if listings:
        r["listings"] = listings
    if extra := {k: v for k, v in (extra or {}).items() if v is not None}:
        r["extra"] = extra
    return r


def person(role: str, name: dict, **extras) -> dict:
    """{role, first, last, ...}: a source's {first, last, ...} with its role."""
    return {"role": role, **name, **{k: v for k, v in extras.items() if v is not None}}


def name_parts(name: str) -> dict | None:
    """One printed name as {first, last}, without "Dr.", "Professor" or a
    degree ("Steven Franconeri, PhD"); a surname alone has first "". None for
    a name that is only those, or an email address, which is not kept."""
    name = HONORIFIC.sub("", DEGREES.sub("", " ".join(name.split()))).strip(" ,")
    if not name or "@" in name:
        return None
    return {"first": "", "last": name} if len(name.split()) == 1 else split_name(name)


def advisors(line: str | None) -> list[dict]:
    """The advisors on an advisor line (see names)."""
    return names(line, "advisor")


def names(line: str | None, role: str) -> list[dict]:
    """The people a line of names names, as {role, first, last, affiliation?}.

    Lines name one or more people, separated by commas, semicolons, "and" or
    "&" ("Risa Brooks, Dacey, Ferrie"), each possibly followed by an
    affiliation in parentheses, as pipeline.parse_expo.affiliations writes
    them ("Joseph Contessa (Yale University)"). An item after a comma that
    names an institution ("Federal Reserve Bank of New York") is the previous
    person's affiliation, and a suffix ("Jr.", "II") or a degree ("MD") the
    end of the previous person's name.
    """
    if not line:
        return []
    # Separators inside parentheses belong to the affiliation.
    shielded = re.sub(r"\([^)]*\)", lambda m: m.group(0).replace(",", "\0").replace(";", "\1").replace("&", "\2").replace(" and ", " \3 "), line)
    out: list[dict] = []
    for part in ADVISOR_SEPARATOR.split(shielded):
        part = part.replace("\0", ",").replace("\1", ";").replace("\2", "&").replace(" \3 ", " and ").strip()
        if not part:
            continue
        m = re.fullmatch(r"(.*?)\s*\(([^)]*)\)", part, re.S)
        name, affiliation = (m.group(1), m.group(2).strip()) if m else (part, None)
        if out and not affiliation and INSTITUTION.search(name):
            out[-1].setdefault("affiliation", name)
            continue
        if out and name.lower().rstrip(".") in SUFFIXES:
            out[-1]["last"] += f" {name}"
            continue
        if out and DEGREE.match(name):
            if affiliation:
                out[-1].setdefault("affiliation", affiliation)
            continue
        if parts := name_parts(name):
            out.append(person(role, parts, affiliation=affiliation))
        else:
            flag(repr(line), f"left out {name!r}, which names no {role}")
    return out


def fold_abstracts(abstracts: list[str]) -> str | None:
    """The distinct abstracts, joined; an abstract differing from an earlier
    one only in formatting (spacing, punctuation, word order) is dropped. A
    poster's listings often carry one abstract extracted slightly differently."""
    seen: dict[tuple[str, ...], str] = {}
    for a in abstracts:
        if a:
            seen.setdefault(tuple(sorted(words(a))), a)
    return "\n\n".join(dict.fromkeys(seen.values())) or None


def similar(a: set[tuple[str, ...]], b: set[tuple[str, ...]]) -> bool:
    """Whether two abstracts, by their trigrams, are one abstract extracted or
    lightly edited differently."""
    union = a | b
    return bool(union) and len(a & b) / len(union) >= MIN_OVERLAP


def poster_groups(listings: list[dict]) -> list[list[dict]]:
    """Every listing in exactly one group of listings of the same poster,
    ordered by id: same year, and near-identical abstracts or the same title
    and advisor. A poster presented by several students may be listed once
    per presenter. Listings without titles (the 2003 Symposium's) are the
    same only by their abstracts."""
    links = []
    by_year: dict[int, list[dict]] = {}
    for e in listings:
        by_year.setdefault(e["year"], []).append(e)
    for entries in by_year.values():
        grams = [trigrams(e["abstract"]) for e in entries]
        for i, a in enumerate(entries):
            for j in range(i):
                b = entries[j]
                same_listing = a["advisor"] and a["title"] and words(a["title"]) == words(b["title"] or "") and words(a["advisor"]) == words(b["advisor"] or "")
                if same_listing or similar(grams[i], grams[j]):
                    links.append((a["id"], b["id"]))

    by_id = {e["id"]: e for e in listings}
    return [[by_id[i] for i in ids] for ids in components(by_id, links)]


def middles_conflict(a: dict, b: dict) -> bool:
    """Whether two people of one first given name and surname have middle names
    that begin differently ("Jessica J. Lee", "Jessica S. Lee"), so are two
    people. A middle name only one of them is printed with is no conflict, and a
    preferred name in parentheses is not a middle name."""
    x, y = (words(re.sub(r"\([^)]*\)", "", p["first"]))[1:] for p in (a, b))
    return any(m[0] != n[0] for m, n in zip(x, y))


LISTING_EXTRAS = ("format", "subjects", "department", "forager_id", "abstract_source", "project")


def fold_listings(source: str, listings: list[dict]) -> list[dict]:
    """Expo or Symposium listings ({id, year, presenters, advisor, title,
    abstract, page, source, ...}, as pipeline.parse_expo gives them) as one
    record per poster (see poster_groups).

    A poster's record takes its id, title, page, url and extras from its first
    listing; its people are every listing's presenters, then every listing's
    advisors, each once (by first given name and surname, as first printed, unless
    their middle names conflict); its abstract is the listings' distinct
    abstracts (see fold_abstracts). A poster listed more than once also keeps every
    listing, without year and source, under listings, which is how the next
    run keeps their ids (see expand_listings).

    Flags (see flag) listings joined by title and advisor whose abstracts
    differ, and two names taken for one person's that aren't the same."""
    out = []
    for group in poster_groups(listings):
        first = group[0]
        if not all(similar(trigrams(a["abstract"]), trigrams(b["abstract"])) for a, b in combinations(group, 2)):
            flag(first["id"], f"one poster with {', '.join(e['id'] for e in group[1:])}, though their abstracts differ: {first['title']!r}")
        people: list[dict] = []
        seen: dict[tuple, list[dict]] = {}
        for role, found in [("student", p) for e in group for p in e["presenters"]] + [("advisor", a) for e in group for a in advisors(e["advisor"])]:
            # "Claudia M. Haase" on one listing is "Claudia Haase" on another.
            key = (role, tuple(words(found["first"])[:1]), tuple(words(found["last"])))
            same = next((p for p in seen.get(key, []) if not middles_conflict(p, found)), None)
            if same is None:
                seen.setdefault(key, []).append(found)
                people.append(found if role == "advisor" else person("student", found))
            elif words(full_name(found)) != words(full_name(same)):
                flag(first["id"], f"took {role}s {full_name(same)} and {full_name(found)} for one person")
        out.append(record(
            first["id"], source, "presentation", first["year"], first["title"], people,
            fold_abstracts([e["abstract"] for e in group]), first["source"], first["page"],
            listings=[{k: v for k, v in e.items() if k not in ("year", "source", "text")} for e in group] if len(group) > 1 else None,
            extra={k: first.get(k) for k in LISTING_EXTRAS},
            text="\n\n".join(dict.fromkeys(e["text"] for e in group if e.get("text"))) or None,
        ))
    return out


def expand_listings(records: list[dict]) -> list[dict]:
    """The listings Expo or Symposium records were folded from, as
    {id, year, title, presenters, page}, for keeping their ids across runs."""
    out = []
    for r in records:
        if "listings" in r:
            out += [{**e, "year": r["year"]} for e in r["listings"]]
        else:
            presenters = [{k: v for k, v in p.items() if k != "role"} for p in r["people"] if p["role"] == "student"]
            out.append({"id": r["id"], "year": r["year"], "title": r["title"], "presenters": presenters, "page": r["page"]})
    return out


def merge_patch(target, patch):
    """RFC 7396: patch's keys replace target's, recursively; null deletes a key."""
    if not isinstance(patch, dict):
        return patch
    merged = dict(target) if isinstance(target, dict) else {}
    for k, v in patch.items():
        if v is None:
            merged.pop(k, None)
        else:
            merged[k] = merge_patch(merged.get(k), v)
    return merged


def check(r: dict, source: str) -> None:
    """Raise if a record is not in the shape the module docstring gives."""
    if list(r)[: len(REQUIRED)] != list(REQUIRED) or not set(r) <= set(FIELDS):
        raise ValueError(f"{r.get('id')}: fields {list(r)}")
    if r["source"] != source or r["kind"] not in KINDS:
        raise ValueError(f"{r['id']}: source {r['source']!r}, kind {r['kind']!r}")
    if r["text"] is not None and (not isinstance(r["text"], str) or not r["text"]):
        raise ValueError(f"{r['id']}: text {r['text']!r:.40}")
    if not isinstance(r["year"], int) or not isinstance(r["url"], str) or not r["url"]:
        raise ValueError(f"{r['id']}: year {r['year']!r}, url {r['url']!r}")
    if r["title"] is not None and (not isinstance(r["title"], str) or not r["title"].strip()):
        raise ValueError(f"{r['id']}: title {r['title']!r}")
    for p in r["people"]:
        if p.get("role") not in ROLES or not isinstance(p.get("first"), str) or not p.get("last"):
            raise ValueError(f"{r['id']}: person {p}")


# A Roman numeral after a name ("John Hughes III") stays in capitals.
NUMERAL = re.compile(r"^[IVX]+$")


# Lowercase words a name keeps lowercase ("Ludwig van Beethoven", "Inés de la
# Cruz", "José Ortega y Gasset"). Wider than pipeline.common.PARTICLES, which
# also decides where a surname begins and which of its words are matched:
# "e" there would give "John E Smith" the surname "E Smith", and
# "das" and "do" would drop the surnames Das and Do from matching.
LOWERCASE = {"al", "bin", "da", "das", "de", "del", "della", "den", "der", "di", "do", "dos", "du", "e", "el", "ibn", "la", "le", "ten", "ter", "van", "von", "y"}


def unshout(name: str) -> str:
    """A name with each word a source printed in capitals ("ANDREA MARCOS
    HADJÓPULOS", NURJ's bylines) in title case, and each word typed all in
    lowercase ("Lucy london") capitalized, but for particles (see LOWERCASE)
    and the parts after a hyphen or apostrophe; initials ("MJ Kim") and
    numerals stay as written."""

    def fix(m: re.Match) -> str:
        w = m.group()
        if len(w) >= 3 and w.isupper() and not NUMERAL.match(w):
            return w[0] + w[1:].lower()
        if w.islower() and m.start() and name[m.start() - 1] in "'’-":
            return w  # after an apostrophe or hyphen ("D’angelo", "Hye-won")
        if w.islower() and w not in LOWERCASE:
            return w[0].upper() + w[1:]
        return w

    return re.sub(r"[^\W\d_]+", fix, name)


def not_own_advisor(people: list[dict]) -> list[dict]:
    """These people without any student given again as an advisor, as a few
    programs print one ("Joshua Inwald / Faculty Advisor: Joshua Inwald"). Only
    the very same name counts: a student and an advisor may share a surname."""
    students = {(p["first"], p["last"]) for p in people if p["role"] == "student"}
    return [p for p in people if p["role"] == "student" or (p["first"], p["last"]) not in students]


def flag_own_advisors(dropped: list[tuple[dict, str]]) -> None:
    """Flag each (record, name) not_own_advisor left an advisor out of, with
    what tells a misprint from a student and an advisor who share a name: who
    else the record names as advisor, and how many other records name one so."""
    known = [(r["id"], full_name(p)) for r in load() for p in r["people"] if p["role"] == "advisor"] if dropped else []
    for r, name in dropped:
        others = len({id for id, n in known if n == name and id != r["id"]})
        left = ", ".join(full_name(p) for p in r["people"] if p["role"] == "advisor")
        flag(r["id"], f"left out advisor {name}, its student's name too (other records naming an advisor {name}: {others}; this one's other advisors: {left or 'none'}): {r['title']!r}")


def write(source: str, records: list[dict]) -> list[dict]:
    """Unshout every person's name (see unshout), drop and flag students given
    as their own advisors (see not_own_advisor), apply the overrides for
    data/records/<source>.jsonl, check every record and write them sorted by
    id. The overrides come last, so one can put back an advisor who does share
    a student's name. Returns the records written."""
    name = f"records/{source}.jsonl"
    dropped = []
    for r in records:
        for p in r["people"]:
            p["first"], p["last"] = unshout(p["first"]), unshout(p["last"])
        kept = not_own_advisor(r["people"])
        dropped += [(r, full_name(p)) for p in r["people"] if p not in kept]
        r["people"] = kept
    flag_own_advisors(dropped)
    by_id = {r["id"]: r for r in records}
    if len(by_id) != len(records):
        raise ValueError(f"{source}: duplicate ids")
    for o in map(json.loads, OVERRIDES.open()):
        if o["file"] == name:
            by_id[o["id"]] = merge_patch(by_id[o["id"]], o["patch"])
    out = [by_id[k] for k in sorted(by_id)]
    for r in out:
        check(r, source)
    RECORDS_DIR.mkdir(exist_ok=True)
    path = RECORDS_DIR / f"{source}.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out))
    print(f"wrote {len(out)} records to {path}")
    return out


def load(*sources: str) -> list[dict]:
    """The records of the given sources (all by default), in SOURCES order."""
    out = []
    for source in sources or SOURCES:
        path = RECORDS_DIR / f"{source}.jsonl"
        if path.exists():
            out += [json.loads(line) for line in path.open()]
    return out
