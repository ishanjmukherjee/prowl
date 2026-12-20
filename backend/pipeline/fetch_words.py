"""Download two lists of English words into data/raw/scowl/ and data/raw/wordfreq/, and write the words they vouch for to data/words.txt.gz.

Search reads a query word that no project uses as a word that some do
(search.Spelling.meant), which mends "memroy" and, left to itself, also reads
"deadline" as "headline" and "fortnite" as "fortnight": the projects' own
words cannot say which of the two a word is. These lists can, so a word in
either is left as typed.

Saved:

- scowl/scowl-2020.12.07.tar.gz: SCOWL, Kevin Atkinson's spelling word lists,
  from wordlist.aspell.net, in sizes from 10 (the commonest words) to 95.
  It is edited by hand and holds no misspellings, and nothing coined since
  about 2015: no "esports", no "snapchat".
- wordfreq/large_en.msgpack.gz: the English frequencies of Robyn Speer's
  wordfreq, counted over Wikipedia, subtitles, news, books, the web, Twitter
  and Reddit up to 2021, at the commit that last changed them. It holds the
  new words, and every common misspelling too, each with how often it is
  written.

Written: data/words.txt.gz, a word a line after the lines that start "#":
SCOWL's words, capitalized words and names in American spelling up to size
SCOWL_SIZE, and wordfreq's words at a Zipf frequency of MIN_ZIPF or more.
MIN_ZIPF is set between the two kinds wordfreq mixes: of 36 well-known
misspellings ("definately", "seperate", "untill") the commonest is at 2.97,
and "esports", "fortnite", "airbnb" and "snapchat" are from 3.21 up. Only
words search could read as another are kept, those of search.MIN_BEGUN
letters or more.

SCOWL's license asks that its copyright notice go with every copy, and
wordfreq's data is under CC BY-SA 4.0; the written file's first lines credit
both, and SCOWL's whole notice is the Copyright file in its archive.

Usage: uv run python -m pipeline.fetch_words [--refresh]
"""

import argparse
import gzip
import re
import tarfile
from pathlib import Path

import msgpack

from pipeline.common import DATA_DIR
from pipeline.download import Manifest

SCOWL = "https://downloads.sourceforge.net/wordlist/scowl-2020.12.07.tar.gz"
WORDFREQ = "https://raw.githubusercontent.com/rspeer/wordfreq/ec48c0a1237f271b343fa4e38fb896c8da587804/wordfreq/data/large_en.msgpack.gz"
WORDS = DATA_DIR / "words.txt.gz"
SCOWL_LISTS = re.compile(r"/final/(?:english|american)-(?:words|upper|proper-names)\.(\d+)$")
SCOWL_SIZE = 70
MIN_ZIPF = 3.1
MIN_LETTERS = 4  # search.MIN_BEGUN: a shorter word is never read as another
CREDIT = """\
# English words, for search.Spelling.meant; written by pipeline.fetch_words from:
# SCOWL 2020.12.07 (http://wordlist.aspell.net), Copyright 2000-2018 by Kevin Atkinson,
#   whose permission notice is the Copyright file of data/raw/scowl/scowl-2020.12.07.tar.gz
# wordfreq (https://github.com/rspeer/wordfreq) by Robyn Speer, its data of 2021, under CC BY-SA 4.0
"""


def scowl(archive: Path) -> set[str]:
    """The words of SCOWL's American lists up to SCOWL_SIZE, in lower case."""
    out = set()
    with tarfile.open(archive) as tar:
        for member in tar:
            m = SCOWL_LISTS.search(member.name)
            if m and int(m[1]) <= SCOWL_SIZE:
                out.update(tar.extractfile(member).read().decode("latin-1").lower().split())
    return out


def frequent(pack: Path) -> set[str]:
    """wordfreq's words at MIN_ZIPF or more. Its file is a header and then a
    list of words for each hundredth of a power of ten, the commonest first:
    list i holds the words written once in 10^(i/100) words, a Zipf
    frequency of 9 - i/100."""
    header, *lists = msgpack.unpackb(gzip.decompress(pack.read_bytes()))
    if header != {"format": "cB", "version": 1}:
        raise SystemExit(f"{pack.name} is not in the format wordfreq reads: {header}")
    return {w for i, words in enumerate(lists) if 9 - i / 100 >= MIN_ZIPF for w in words}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--refresh", action="store_true", help="refetch the saved lists")
    args = parser.parse_args()
    gz = lambda b: b.startswith(b"\x1f\x8b")
    saved = []
    for source, url in (("scowl", SCOWL), ("wordfreq", WORDFREQ)):
        m = Manifest(source)
        saved.append(m.save(url.rsplit("/", 1)[1], url, refresh=args.refresh, check=gz))
        if saved[-1] is None:
            raise SystemExit(f"{source}'s list could not be fetched; {WORDS.name} is unchanged")
        m.write()
    curated, common = scowl(saved[0]), frequent(saved[1])
    words = sorted(w for w in curated | common if w.isalpha() and len(w) >= MIN_LETTERS)
    # mtime=0 so the same lists always give the same bytes.
    WORDS.write_bytes(gzip.compress((CREDIT + "\n".join(words) + "\n").encode(), mtime=0))
    print(f"{WORDS.name}: {len(words)} words, {len(set(words) - curated)} of them from wordfreq alone")


if __name__ == "__main__":
    main()
