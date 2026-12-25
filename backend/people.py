"""The people named on projects, and matching typed names against them.

Each person is a distinct name in one role, "student" (a grant awardee, Expo
presenter, Leopold Fellow, thesis writer or NURJ author) or "advisor" (a
grant's advisor, one on an Expo listing's advisor line, the faculty member a
fellowship's project is under, or a thesis's or NURJ paper's advisor), with
the projects that name them and the names as printed (shown). A name is
stored only as its parts:

- first: given names, including a preferred name the source puts in
  parentheses ("Xinyuan (Joyce) Pu" has first names Xinyuan and Joyce)
- middle: any further given names and initials
- last: the surname as printed

Everything a searcher might type differently lives on the matching side,
built at startup and never stored: word order (a query's words are compared
with a person's name parts in any order), accents and case, apostrophes and
hyphens (O'Connor is "oconnor" and "connor"), nicknames (NICKNAMES_SOURCE, plus
first names one of which is a prefix of the other, as in pipeline.records.first_match),
typos (edit distance, scaled to word length) and spelling by sound (Metaphone,
checked against spelling).

A person matches a query when some query word matches their surname; each
query word and each name part counts once, best matches first. Typo and sound
matches apply only to query words that no project's own text uses, alone or
with an s after it, as a plural or a possessive with its apostrophe dropped:
"Benford's Law" keeps "benford" from being a typo of Binford, and "dancers"
keeps "dancer" from being Danner.

pins() decides when a query names someone confidently enough that search
should put their projects first, and named() which printed names on those
projects it took for them, for the site to mark. A missed name only falls back to the normal
ranking, while a wrong pin buries a topic search's results with nothing on
screen to say why, so the rules favor precision:

- Two or more query words match one person (one of them their surname): the
  query is a name, possibly with topic words added ("han liu robotics"). Any
  kind of match counts; a typo in a full name is still a name search.
- The query is one word that matches surnames, and no project's own text
  (titles, abstracts, cards, glosses, less the names of the project's own
  people) uses that word: there it names people, so "luey" pins and "rice" or
  "stone" do not. If the word is someone's exact
  surname, only exact matches pin, not names it is also a typo of.
- An advisor's surname that is hardly a word at all pins that surname's
  advisors whatever else is typed ("allada sleep"): one that is not in the
  list of English words, which holds well-known names too ("smith", "darwin"),
  and that fewer than MIN_USES projects' own text uses, which leaves out what
  the list lacks but projects are about ("raman spectroscopy"). One use is let
  pass, as a card may name another project's advisor. Not students' surnames:
  those are more often a famous name than anyone's search ("chagas disease").
- A word beside it says that an advisor's surname, spelled exactly, is meant
  as one: a title before it ("professor rice") or "lab" after it ("bass lab",
  "allada's lab circadian"). It pins that surname's advisors, not students of
  that name, and does so though projects use the word: wherever an advisor's
  surname stands so in the projects' own titles and abstracts, it is
  someone's name. "group" counts only after a surname fewer than MIN_USES
  projects use as a word, as there are Christian groups and an advisor named Christian. The
  words that say so don't count as words added to the name, so "professor
  allada" lists the newest first, as a name alone does, and a title is passed
  over before any name.

completions lists the names the search box finishes as gray text, which the
frontend matches against what is typed (completion in
frontend/src/search/names.ts). A whole first word, then a space and a
letter, is enough to be offered the names that go on that way ("david u"). A first word alone is completed only
once it can be nothing but a name, beginning no word the projects' text uses
as a word.
An accepted completion is "First Last" or "Last First", which pins as any
two words of one name do.

Usage: uv run python -m people QUERY
"""

import argparse
import bisect
import functools
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable
from functools import cached_property
from itertools import pairwise

import jellyfish
from nicknames import NickNamer

from pipeline.common import PARTICLES, SUFFIXES, english_words
from pipeline.common import fold as fold_text
from pipeline.records import MIN_PREFIX

NICKNAMES_SOURCE = "nicknames (github.com/carltonnorthern/nicknames, Apache-2.0)"
HONORIFICS = {"dr", "prof", "professor"}
LABS = {"lab", "laboratory"}  # after a surname, whose lab it is (see pins)
MIN_USES = 2  # projects that use a surname as a word before it is taken for one (see pins)
MIN_RARE = 4  # letters: the list of English words has none shorter
MIN_FUZZY = 4  # shorter words match only exactly: Li and Lu are different surnames
# How well a query word matches a name part, by the closest relation found.
EXACT = 1.0
NICKNAME = 0.9  # also a prefix: Chris / Christopher
TYPO = 0.75
SOUND = 0.6
# Metaphone codes are coarse (Katica and Queitoga are both KTK), so a sound
# match must also be this similar as spelled (Jaro-Winkler): Kaitlyn / Caitlin
# score 0.81, Stephen / Steven 0.89, Katica / Queitoga 0.51.
MIN_SOUND_SPELLING = 0.75
# A name's first word alone is completed from this many letters at the
# fewest, and only once they begin no word the projects' text uses as a word
# (see People.completions).
MIN_COMPLETE = 4
# A word in names is still a word, for completions, where more than this many
# times as many projects' prose writes it in lower case as names begin with it.
TEXT_PER_NAME = 2


def fold(s: str) -> str:
    if s.isascii():  # which only case can change
        return s.casefold()
    return unicodedata.normalize("NFKD", fold_text(s)).encode("ascii", "ignore").decode().casefold()


@functools.cache
def forms(word: str) -> tuple[str, ...]:
    """The ways a name word can be typed: its letter runs ("o", "connor") and,
    when there are several, all of them joined ("oconnor")."""
    runs = re.findall(r"[a-z0-9]+", fold(word))
    return tuple(dict.fromkeys(runs + ["".join(runs)] if len(runs) > 1 else runs))


def letters(word: str) -> int:
    """The ASCII letters and digits a lowercase word has, as bits of a 64-bit
    number: one for each letter, some of them shared with a digit. Other
    characters are left out (see search.Spelling.near)."""
    return functools.reduce(lambda bits, c: bits | 1 << ord(c) % 64, filter(str.isascii, word), 0)


def query_words(query: str) -> list[str]:
    """A query's words, with apostrophes dropped so "o'brien" is "obrien"."""
    return re.findall(r"[a-z0-9]+", fold(re.sub("['\u2019]", "", query)))


def split_name(record: dict) -> dict:
    """A {first, last} record from the sources as first, middle and last names."""
    given = record["first"]
    preferred = re.findall(r"\(([^)]*)\)", given)
    words = [w for w in re.sub(r"\([^)]*\)", " ", given).split() if fold(w).strip(".") not in HONORIFICS]
    return {"first": words[:1] + [p.strip() for p in preferred if p.strip()], "middle": words[1:], "last": record["last"]}


class People:
    def __init__(self, projects: list[dict]) -> None:
        # Every word of every project's own text (titles, abstracts, cards,
        # glosses) except the names of that project's people: "Ann Bradlow
        # speech lab" on Bradlow's card names her, it does not use "bradlow"
        # as a word. prose keeps each project's own text but its cards'
        # queries, which are written in lower case, for completions, with
        # the words of its people's names.
        self.uses: Counter[str] = Counter()  # each, by how many projects use it
        self.prose: list[tuple[set[str], list[str]]] = []
        found: dict[tuple, dict] = {}
        for p in projects:
            mentions = [(x["role"], x) for r in p["records"] for x in r["people"] if x["first"].strip()]
            for e in p["entries"]:
                mentions += [("student", x) for x in e["presenters"]]
                mentions += [("advisor", x) for x in e["advisors"]]
            for role, x in mentions:
                key = (role, fold(x["first"]).strip(), fold(x["last"]).strip())
                person = found.setdefault(key, {**split_name(x), "role": role, "projects": [], "shown": [], "year": 0})
                if p["id"] not in person["projects"]:
                    person["projects"].append(p["id"])
                    person["year"] = max(person["year"], *(r["year"] for r in p["records"]))
                if (shown := f"{x['first']} {x['last']}") not in person["shown"]:
                    person["shown"].append(shown)

            own_names = {f for _, x in mentions for word in f"{x['first']} {x['last']}".split() for f in forms(word)}
            texts = [p["title"], *(c["gloss"] or "" for c in p["cards"]), *(x for e in p["entries"] for x in (e["title"], e["abstract"]))]
            queries = []
            for card in (c["card"] for c in p["cards"]):
                texts += [card.get("gloss", ""), *card["fields"], *card["concepts"]]
                texts += [f"{k} {v}" for k, v in card["acronyms"].items()]
                queries += card["queries"]
            texts = list(filter(None, texts))
            self.prose.append((own_names, texts))
            self.uses.update({w for text in texts + queries for w in query_words(text)} - own_names)
        self.text_words = set(self.uses)
        self.people = list(found.values())

        # name word -> (person, which part) for every typable form of every part
        self.words: dict[str, set[tuple[int, str]]] = defaultdict(set)
        for i, person in enumerate(self.people):
            for kind in ("first", "middle", "last"):
                parts = [person["last"]] if kind == "last" else person[kind]
                for part in parts:
                    for word in part.split():
                        for f in forms(word):
                            self.words[f].add((i, kind))
        # The surname words of advisors, particles and suffixes only where
        # they are the whole surname.
        self.advisors = {
            w
            for w, named in self.words.items()
            for i, kind in named
            if kind == "last" and self.people[i]["role"] == "advisor" and (w not in PARTICLES | SUFFIXES or self.only_particles(i))
        }
        self.rare = {w for w in self.advisors - english_words() if len(w) >= MIN_RARE and self.uses[w] < MIN_USES}
        self.by_sound: dict[str, set[str]] = defaultdict(set)
        for w in self.words:
            if len(w) >= MIN_FUZZY:
                self.by_sound[jellyfish.metaphone(w)].add(w)
        self.namer = NickNamer()
        # In order, to find the name words a word begins, and by length, to
        # find those a typo away.
        self.sorted_words = sorted(self.words)
        self.sized: dict[int, list[tuple[str, int]]] = defaultdict(list)
        for w in self.sorted_words:
            self.sized[len(w)].append((w, letters(w)))
        # A query's words are matched again by each search it is part of,
        # one a filter, a page or a letter typed, and by named after pins.
        self.typos = functools.lru_cache(maxsize=4096)(self.typos)
        self.pinned = functools.lru_cache(maxsize=256)(self.pinned)

    def typos(self, q: str) -> tuple[str, ...]:
        """Name words a typo away from q: one edit for words under 8 letters, two from 8."""
        if len(q) < MIN_FUZZY:
            return ()
        limit = 1 if len(q) < 8 else 2
        own = letters(q)
        # An edit changes at most two of the letters a word has: the one it
        # takes out and the one it puts in. So words whose letters differ by
        # more are passed over without measuring the distance.
        return tuple(
            w
            for n in range(max(MIN_FUZZY, len(q) - limit), len(q) + limit + 1)
            for w, has in self.sized.get(n, ())
            if (own ^ has).bit_count() <= 2 * limit and jellyfish.damerau_levenshtein_distance(q, w) <= limit
        )

    def beginning(self, q: str) -> list[str]:
        """Name words of MIN_PREFIX letters or more that q begins, or that begin q."""
        first = bisect.bisect_left(self.sorted_words, q)
        last = bisect.bisect_left(self.sorted_words, q + "\uffff")
        return self.sorted_words[first:last] + [q[:n] for n in range(MIN_PREFIX, len(q)) if q[:n] in self.words]

    def word_matches(self, q: str, verbatim: bool = False) -> dict[str, float]:
        """Name words that query word q may be meant as, with how well each
        matches. With verbatim, not those it would be a misspelling of: a
        nickname is another name for someone, and a typo is not."""
        found = {q: EXACT} if q in self.words else {}

        def add(w: str, quality: float) -> None:
            if w in self.words and quality > found.get(w, 0):
                found[w] = quality

        for nickname in self.namer.nicknames_of(q) | self.namer.canonicals_of(q):
            add(nickname, NICKNAME)
        # The list spells a full name one way; the data may spell it another
        # ("maddie" -> Madeline, not Madeleine). Only full names: "will" ->
        # Bill -> Hill is no name for Will.
        for full in self.namer.canonicals_of(q):
            for w in self.typos(full):
                add(w, TYPO)
        if len(q) >= MIN_PREFIX:
            # pipeline.records.first_match on words already folded and split
            for w in self.beginning(q):
                if w != q:
                    add(w, NICKNAME)
        # A word the projects' own text uses is a word, not a misspelled name
        # ("than" is not a typo of Ethan, nor "arab" of Aran).
        if not verbatim and len(q) >= MIN_FUZZY and q not in self.text_words and q + "s" not in self.text_words:
            for w in self.typos(q):
                add(w, TYPO)
            for w in self.by_sound.get(jellyfish.metaphone(q), ()):
                if jellyfish.jaro_winkler_similarity(q, w) >= MIN_SOUND_SPELLING:
                    add(w, SOUND)
        return found

    def match(self, query: str, verbatim: bool = False) -> list[dict]:
        """People a query names, best first: {person, score, words}, where words
        maps each query word that matched to (name word, its quality)."""
        # person -> every (quality, query word, part kind, name word) that
        # matches; nicknames and prefixes count only against given names
        options: dict[int, list[tuple[float, str, str, str]]] = defaultdict(list)
        for q in dict.fromkeys(query_words(query)):
            for w, quality in self.word_matches(q, verbatim).items():
                for i, kind in self.words[w]:
                    if not (kind == "last" and quality == NICKNAME and w != q):
                        options[i].append((quality, q, kind, w))

        out = []
        for i, found in options.items():
            # Best matches first, each query word and each name part used
            # once: "hong kong" is not Hong twice.
            matched: dict[str, tuple[float, str, str]] = {}
            used = set()
            for quality, q, kind, w in sorted(found, reverse=True):
                if q not in matched and (kind, w) not in used:
                    matched[q] = (quality, kind, w)
                    used.add((kind, w))
            # A particle or a suffix alone ("van", "jr") does not name anyone.
            surname = [m for m in matched.values() if m[1] == "last" and (m[2] not in PARTICLES | SUFFIXES or self.only_particles(i))]
            if surname:
                out.append({"person": self.people[i], "score": sum(m[0] for m in matched.values()), "words": {q: (m[2], m[0]) for q, m in matched.items()}})
        return sorted(out, key=lambda m: -m["score"])

    def introduced(self, words: list[str]) -> tuple[list[str], set[str]]:
        """A query's words without those that only say that a name is one (a
        title, or the "lab" of someone's lab), and the advisors' surnames
        among them that they say it of."""
        rest: list[str] = []
        surnames = set()
        titled = False  # whether a title came before, with at most particles since
        for w in words:
            if w in HONORIFICS:
                titled = True
                continue
            if rest and (w in LABS or w == "group"):
                # "allada's lab", which query_words reads as "alladas lab"
                owner = rest[-1] if rest[-1] in self.advisors else rest[-1].removesuffix("s")
                if owner in self.advisors and (w in LABS or self.uses[owner] < MIN_USES):
                    rest[-1] = owner
                    surnames.add(owner)
                    continue
            rest.append(w)
            if titled and w in self.advisors:
                surnames.add(w)
            titled = titled and w in PARTICLES
        return rest, surnames

    def pinned(self, query: str, verbatim: bool = False) -> tuple[list[dict], list[str]]:
        """The matches of the people a query names confidently enough to
        pin, by the module docstring's rules; and the query's words, less
        those that only introduce a name."""
        words, surnames = self.introduced(query_words(query))
        matches = self.match(" ".join(words), verbatim)
        pinned = [m for m in matches if len(m["words"]) >= 2]

        def advisors(surnames: Iterable[str]) -> list[dict]:
            return [m for m in matches if m["person"]["role"] == "advisor" and any(m["words"].get(w, ("", 0))[1] == EXACT for w in surnames)]

        if not pinned:
            pinned = advisors(surnames)
        if not pinned and len(words) == 1 and words[0] not in self.text_words:
            exact = [m for m in matches if m["words"][words[0]][1] == EXACT]
            pinned = exact or matches
        return pinned or advisors(self.rare.intersection(words)), words

    def pins(self, query: str, verbatim: bool = False) -> tuple[dict[str, float], bool]:
        """The projects to put first for a query, each with the best score of
        a pinned person naming it; and whether the query has words beyond the
        pinned names."""
        pinned, words = self.pinned(query, verbatim)
        scores: dict[str, float] = {}
        for m in pinned:
            for pid in m["person"]["projects"]:
                scores[pid] = max(scores.get(pid, 0.0), m["score"])
        return scores, any(len(m["words"]) < len(words) for m in pinned)

    def may_name(self, query: str) -> bool:
        """Whether a query has a word that only its letters can find, as a
        name: a word of someone's name that no project's own text uses
        ("killian"), or, when it is the query's only word, a surname that
        some do ("rice"). Search fuses such a query so that the side that
        cannot read names does not outvote the one that can. It is wider
        than what pins: "liv killian" pins no one, Liv not being known as
        Olivia, and still should find Killian."""
        words = query_words(query)
        if len(words) == 1 and any(kind == "last" for _, kind in self.words.get(words[0], ())):
            return True
        return any(w in self.words and w not in self.text_words for w in words)

    def named(self, query: str, verbatim: bool = False) -> dict[str, list[str]]:
        """For each project a query pins, the names printed on it of the
        people it pins for: what made it come first."""
        out: dict[str, list[str]] = defaultdict(list)
        for m in self.pinned(query, verbatim)[0]:
            for pid in m["person"]["projects"]:
                out[pid] += [s for s in m["person"]["shown"] if s not in out[pid]]
        return dict(out)

    @cached_property
    def completions(self) -> list[tuple[str, int | None, bool]]:
        """The names the search box completes, likeliest first: each person's
        "First Last" and "Last First", once for each given name (a preferred
        name included; a lone initial is skipped for the first further given
        name, so "J. Lewis Wallace" is "Lewis Wallace"). A name in two roles
        is one name, ranked by all its projects; ties go to the most recent,
        then alphabetically.

        Each comes with when its first word may start a completion, which
        turns on the words the projects' own text uses as words: every word
        that is in no one's name ("robotics", "uttar"), and those that are
        part of a name but are written in lower case, not as a name, in the
        prose of more than TEXT_PER_NAME times as many projects as names
        begin with them ("young" in over 300 projects against 9 names, "gene"
        in over 300 against 2; "michael" in none).
        A name is often written alone ("the Uttal lab", "Shapiro's work"),
        but in capitals. A name with an s after it, as a possessive with its
        apostrophe dropped, counts as the name.

        - alone: how many of its letters must be typed before that word alone
          is completed: the fewest, from MIN_COMPLETE, that begin no such
          word, or None where every prefix does, so that "rob" typed on the
          way to "robotics" is not offered as Robert.
        - whole: whether that word typed in full, then a space, is completed
          with the names that go on from it: whether it is not such a word
          itself, so that "young a" is not offered as Young Adelaide."""
        names: dict[str, dict] = {}
        for person in self.people:
            given = [f for f in person["first"] if len("".join(forms(f))) > 1]
            given = given or [m for m in person["middle"] if len("".join(forms(m))) > 1][:1]
            for first in given:
                for name in (f"{first} {person['last']}", f"{person['last']} {first}"):
                    key = " ".join(query_words(name))
                    if " " not in key:
                        continue
                    entry = names.setdefault(key, {"name": name, "projects": set(), "year": 0})
                    entry["projects"].update(person["projects"])
                    entry["year"] = max(entry["year"], person["year"])
        begin = Counter(key.split()[0] for key in names)
        in_names = {w for key in names for w in key.split()}
        pairs = {pair for key in names for pair in pairwise(key.split())}

        def stem(w: str) -> str:
            return w[:-1] if w not in in_names and w.endswith("s") and w[:-1] in in_names else w

        # Projects whose prose uses each name word in lower case, in capitals
        # outside a name, and as part of a name.
        lower: Counter[str] = Counter()
        solo: Counter[str] = Counter()
        within: Counter[str] = Counter()
        folded: dict[str, list[tuple[str, bool]]] = {}
        for own, texts in self.prose:
            seen: dict[str, set[str]] = {"lower": set(), "solo": set(), "within": set()}
            for text in texts:
                words = []
                for t in text.split():
                    if t not in folded:
                        folded[t] = [(stem(w), t == t.lower()) for w in query_words(t)]
                    words += folded[t]
                for i, (w, low) in enumerate(words):
                    if w in own or w not in in_names:
                        continue
                    paired = (i > 0 and (words[i - 1][0], w) in pairs) or (i + 1 < len(words) and (w, words[i + 1][0]) in pairs)
                    seen["lower" if low else "within" if paired else "solo"].add(w)
            lower.update(seen["lower"])
            solo.update(seen["solo"])
            within.update(seen["within"])
        is_wordy = {w for w in self.text_words if stem(w) not in in_names}
        is_wordy |= {w for w in in_names if max(lower[w], 0 if within[w] else solo[w]) > TEXT_PER_NAME * begin[w]}
        wordy = sorted(is_wordy)

        def begins_wordy(prefix: str) -> bool:
            i = bisect.bisect_left(wordy, prefix)
            return i < len(wordy) and wordy[i].startswith(prefix)

        def alone(word: str) -> int | None:
            return next((k for k in range(MIN_COMPLETE, len(word) + 1) if not begins_wordy(word[:k])), None)

        ranked = sorted(names.items(), key=lambda kv: (-len(kv[1]["projects"]), -kv[1]["year"], kv[0]))
        return [(e["name"], alone(first), first not in is_wordy) for key, e in ranked for first in [key.split()[0]]]

    def only_particles(self, i: int) -> bool:
        """Whether a person's surname is nothing but particles ("Le", "Du")."""
        return all(fold(w) in PARTICLES for w in self.people[i]["last"].split())


def main() -> None:
    from pipeline.projects import load_projects

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("query")
    parser.add_argument("-n", type=int, default=10)
    args = parser.parse_args()
    people = People(load_projects())
    for m in people.match(args.query)[: args.n]:
        p = m["person"]
        name = " ".join(p["first"][:1] + p["middle"] + [p["last"]]) + (f" ({', '.join(p['first'][1:])})" if p["first"][1:] else "")
        print(f"{m['score']:.2f}  {name}  [{p['role']}]  { {q: w for q, (w, _) in m['words'].items()} }  {p['projects']}")
    print("pins:", people.pins(args.query))


if __name__ == "__main__":
    main()
