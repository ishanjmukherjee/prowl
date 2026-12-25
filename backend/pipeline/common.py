"""What the web server and every pipeline stage share, using only the standard
library so that the server never loads a scraper's dependencies: where the
data lives, how text is folded for matching and tidied for storing, how a full
name splits into first and last, and how linked ids fall into groups."""

import functools
import gzip
import re
import unicodedata
from collections.abc import Iterable
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
RAW_DIR = DATA_DIR / "raw"
WORDS = DATA_DIR / "words.txt.gz"


@functools.cache
def english_words() -> frozenset[str]:
    """The English words of four letters or more, well-known names among them,
    in lower case (see pipeline.fetch_words)."""
    with gzip.open(WORDS, "rt", encoding="utf-8") as fh:
        return frozenset(line.strip() for line in fh if not line.startswith("#"))


# Typographic ligatures (U+FB00-FB06: ff, fi, fl, ffi, ffl, long st, st) as
# the letters they join.
LIGATURES = {c: unicodedata.normalize("NFKC", chr(c)) for c in range(0xFB00, 0xFB07)}


# Curly quotes and apostrophes as the straight ones people type.
STRAIGHT = str.maketrans({"‘": "'", "’": "'", "ʼ": "'", "“": '"', "”": '"'})


def fold(text: str) -> str:
    """Text as matching should compare it: NFKC (math letters, superscripts and
    the like as plain characters) with straight quotes. For comparing only;
    stored text keeps its characters (see tidy)."""
    if text.isascii():  # which neither changes
        return text
    return unicodedata.normalize("NFKC", text).translate(STRAIGHT)


def tidy(text: str) -> str:
    """Text with its characters kept as the source has them: raw C1 control
    characters (Windows-1252 punctuation some pages carry) decoded, accents
    composed (NFC, which changes no character's identity), ligatures written
    as their letters, and whitespace collapsed. Unlike NFKC it keeps curly
    quotes, superscripts, ellipses and the like."""
    text = re.sub(r"[\x80-\x9f]", lambda m: bytes([ord(m.group())]).decode("cp1252"), text)
    text = unicodedata.normalize("NFC", text).translate(LIGATURES)
    return re.sub(r"\s+", " ", text).strip()


# Lower-case words that begin a surname ("Ludwig van Beethoven").
PARTICLES = {"van", "von", "den", "der", "de", "da", "del", "della", "delos", "di", "du", "dos", "la", "le", "al", "el", "ter"}
# Words after a surname that are not part of it ("Jr."), as typed without the period.
SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}


def split_name(name: str) -> dict:
    """A full name as first and last: the last word (with a suffix such as Jr.
    and any particles before it) is the last name, the rest the first. Joining
    them with a space gives the name back. A name written "Last, First" is
    read that way."""
    if "," in name:
        last, first = (s.strip() for s in name.split(",", 1))
        return {"first": first, "last": last}
    words = name.split()
    cut = len(words) - 1
    if cut > 1 and words[cut].lower().rstrip(".") in SUFFIXES:
        cut -= 1
    while cut > 1 and words[cut - 1].lower() in PARTICLES:
        cut -= 1
    return {"first": " ".join(words[:cut]), "last": " ".join(words[cut:])}


def components[T: (str, int)](ids: Iterable[T], links: Iterable[tuple[T, T]]) -> list[list[T]]:
    """The ids in connected groups under the links, each group in id order."""
    parent = {i: i for i in ids}

    def find(x: T) -> T:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in links:
        parent[find(a)] = find(b)
    groups: dict[T, list[T]] = {}
    for i in sorted(ids):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())
