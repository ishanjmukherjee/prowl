"""The project pages and sitemap as HTML and XML, for search engines and
other readers that run no scripts.

The site is drawn by JavaScript, so its pages arrive as an empty shell. A
project's page (/p/NUMBER) arrives instead with the project written out in
plain HTML inside #root: its title, the disciplines it is filed under, each
of its records with its people, abstract and links, and the projects most
like it. It says only what the result on the site says, from search.public,
so it never shows a card's guesses as data. The app replaces it when it
runs, and a browser running scripts hides it till then (.no-script in
index.html), so a visitor never sees it.

A reader that asks for Markdown (Accept: text/markdown) is sent the same
page as Markdown instead, made from the HTML so that the two say the same.

The home page's head describes the site, as the project pages' heads
describe a project, for search results and link previews (home); without
it they had only the note for readers that run no scripts, which says the
page is drawn by JavaScript.

The sitemap lists the home page and every project's page, each under the
number its own page goes by, so that a project reached by several numbers
(a poster's listings each have one) is listed once.
"""

import re
from html import escape
from html.parser import HTMLParser

from pipeline.disciplines import DISCIPLINES

ORIGIN = "https://prowl.nu"
AUTHOR, AUTHOR_URL = "Ishan Mukherjee", "https://ishanjmukherjee.github.io/"

# The picture a shared link shows, for every page: the wordmark over a line
# saying what the site holds (design/card/draw.py draws it).
CARD = (
    f'<meta property="og:image" content="{ORIGIN}/card.png" />'
    '<meta property="og:image:width" content="1200" />'
    '<meta property="og:image:height" content="630" />'
    '<meta property="og:image:alt" content="Prowl: search Northwestern undergraduate research projects" />'
    '<meta name="twitter:card" content="summary_large_image" />'
)
LABEL = {id: label for id, label, _ in DISCIPLINES}
# The name a record's tag gives its source, as the site's tags do.
TAG = {"surg": "SURG", "ay_urg": "AY URG", "expo": "Expo", "symposium": "Symposium", "theses": "Thesis", "nurj": "NURJ", "leopold": "Leopold"}


def names(people: list[str]) -> str:
    return " and ".join(people) if len(people) <= 2 else f"{', '.join(people[:-1])}, and {people[-1]}"


def title(r: dict) -> str:
    """A project's title as the site shows it."""
    return r["title"] or (f"Untitled Project: {r['made_title']}" if r["made_title"] else "Untitled Project")


def url(share: int) -> str:
    return f"{ORIGIN}/p/{share}"


def link(href: str | None, text: str) -> str:
    return f'<a href="{escape(href)}">{escape(text)}</a>' if href else ""


def paragraph(text: str | None) -> str:
    return "".join(f"<p>{escape(part)}</p>" for part in (text or "").split("\n\n") if part.strip())


def line(*parts: str) -> str:
    """A paragraph of the parts given, or nothing if none are."""
    parts = [p for p in parts if p]
    return f"<p>{' '.join(parts)}</p>" if parts else ""


def by(students: list[str], advisors: list[str], who: str = "By") -> str:
    return line(
        f"{who} {escape(names(students))}." if students else "",
        f"Advised by {escape(names(advisors))}." if advisors else "",
    )


def heading(what: str, own: str | None, shown: str) -> str:
    """A record's heading: what it is, and its title where the page's
    differs from it."""
    if own and own.casefold() != shown.casefold():
        what += f": {escape(own)}"
    return f"<h2>{what}</h2>"


def record(x: dict, shown: str) -> str:
    """One of a project's records but a fellowship: what it is, its people,
    abstract and links."""
    tag = f"{TAG[x['source']]} {x['year']}"
    if x["kind"] == "grant":
        what = f"{escape(x['grant'])}, {escape(x['academic_year'])}" if x["source"] == "ay_urg" else f"{tag} grant"
        note = paragraph(x["note"][0].upper() + x["note"][1:]) if x.get("note") else ""
        return f"<section>{heading(what, x['title'], shown)}{by(x['students'], x['advisors'], 'Awarded to')}{note}{line(link(x['url'], 'Winners list'))}</section>"
    if x["kind"] in ("thesis", "paper"):
        what = f"{escape(x['department'])} honors thesis" if x["kind"] == "thesis" else "NURJ paper"
        return (
            f"<section>{heading(f'{what}, {x['year']}', x['title'], shown)}"
            f"{by(x['students'], x['advisors'])}{paragraph(x['abstract'])}"
            f"{line(link(x['pdf'], 'PDF'), link(x['url'], 'Source'))}</section>"
        )
    return "".join(
        f"<section>{heading(f'{tag} poster', e['title'], shown)}"
        f"{by(e['presenters'], e['advisors'], 'Presented by')}{paragraph(e['abstract'])}"
        f"{line(link((e['pdf'] or {}).get('url'), (e['pdf'] or {}).get('kind') or 'PDF'), link(e['url'], 'Listing'))}</section>"
        for e in x["listings"]
    )


def trigrams(text: str) -> set[str]:
    words = re.findall(r"[^\W_]+", text.lower())
    return {" ".join(words[i : i + 3]) for i in range(len(words) - 2)}


def same(a: str, b: str) -> bool:
    """Whether two texts are one, as the site judges them (sameAbstract):
    most of the shorter one's runs of three words are in the other, so a
    copy with other quote marks or a word changed is said once."""
    x, y = sorted((trigrams(a), trigrams(b)), key=len)
    if not x:
        return a.casefold() == b.casefold()
    return len(x & y) / len(x) >= 0.6


def fellowships(xs: list[dict], shown: str) -> str:
    """A faculty project's Leopold fellowships, as the site shows them: whose
    project it is, the fellows year by year, newest first, and what the
    faculty member wrote in offering it, once however many years say it."""
    faculty = list(dict.fromkeys(a for x in xs for a in x["advisors"]))
    years = "".join(
        f"<li>{escape(x['academic_year'])}: {escape(names(x['students']))}"
        + (f" (as &ldquo;{escape(x['title'])}&rdquo;)" if x["title"] and x["title"].casefold() != shown.casefold() else "")
        + "</li>"
        for x in sorted(xs, key=lambda x: x["academic_year"], reverse=True)
    )
    # Years that print the same text with other quote marks or spacing say it once.
    texts: list[str] = []
    for x in xs:
        for t in (x["description"], x["abstract"]):
            if t and not any(same(t, u) for u in texts):
                texts.append(t)
    offered = list(dict.fromkeys(x["offered"] for x in xs if x["offered"]))
    lists = list(dict.fromkeys(x["url"] for x in xs if x["url"]))
    return (
        f"<section><h2>Faculty project of {escape(names(faculty))}, assisted by Leopold Fellows</h2><ul>{years}</ul>"
        + "".join(paragraph(t) for t in texts)
        + line(*(link(u, "Fellows list") for u in lists), *(link(u, "The project as offered to applicants") for u in offered))
        + "</section>"
    )


def project(r: dict, similar: list[dict]) -> str:
    """A project's page as plain HTML, from search.public's view of it and
    of the projects most like it."""
    shown = title(r)
    filed = ", ".join(LABEL[d] for d in r["disciplines"] if d in LABEL)
    fellows = [x for x in r["records"] if x["kind"] == "fellowship"]
    like = "".join(f'<li><a href="/p/{s["share"]}">{escape(title(s))}</a></li>' for s in similar)
    api = f"/api/project/{r['share']}"
    return (
        f'<article class="no-script"><h1>{escape(shown)}</h1>'
        f"{line(f'Filed under {escape(filed)}.' if filed else '')}"
        + "".join(record(x, shown) for x in r["records"] if x["kind"] != "fellowship")
        + (fellowships(fellows, shown) if fellows else "")
        + (f"<h2>Similar projects</h2><ul>{like}</ul>" if like else "")
        + f'<p>This project as JSON: <a href="{api}">{api}</a>.</p></article>'
    )


class Markdown(HTMLParser):
    """Writes the few elements project() uses as Markdown: headings,
    paragraphs, list items and links, the links made absolute."""

    PREFIX = {"h1": "# ", "h2": "## ", "p": "", "li": "- "}

    def __init__(self) -> None:
        super().__init__()
        self.blocks: list[str] = []
        self.text = ""
        self.href: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.PREFIX:
            self.text = ""
        elif tag == "a":
            href = dict(attrs).get("href") or ""
            self.href = ORIGIN + href if href.startswith("/") else href
            self.text += "["

    def handle_endtag(self, tag: str) -> None:
        if tag in self.PREFIX:
            self.blocks.append(self.PREFIX[tag] + self.text.strip())
        elif tag == "ul":
            self.blocks[-1] += "\n"
        elif tag == "a":
            self.text += f"]({self.href})"
            self.href = None

    def handle_data(self, data: str) -> None:
        self.text += data.replace("[", "\\[").replace("]", "\\]") if self.href else data

    def markdown(self) -> str:
        """Blocks are parted by a blank line, but a list's items only by a line break."""
        out = ""
        for b in self.blocks:
            out += b + ("\n" if b.startswith("- ") else "\n\n")
        return re.sub(r"\n{3,}", "\n\n", out).strip() + "\n"


def project_markdown(r: dict, similar: list[dict]) -> str:
    """A project's page as Markdown, for agents that ask for it."""
    parser = Markdown()
    parser.feed(project(r, similar))
    parser.close()
    return parser.markdown() + (
        f"\nThis project's page is {url(r['share'])}. To search Prowl, read {ORIGIN}/llms.txt. "
        f"Prowl was built by {AUTHOR} ({AUTHOR_URL}).\n"
    )


def home(projects: list[dict]) -> str:
    """The home page's description and Open Graph tags, with how many
    projects the index holds and the years their records span."""
    years = [r["year"] for p in projects for r in p["records"] if r.get("year")]
    desc = escape(
        f"Search {len(projects):,} Northwestern undergraduate research projects from {min(years)} to {max(years)}: "
        "SURG and academic-year grants, Expo posters, honors theses, NURJ papers and Leopold fellowships, by topic, method, field or person."
    )
    return (
        f'<meta name="description" content="{desc}" />'
        '<meta property="og:title" content="Prowl" />'
        f'<meta property="og:url" content="{ORIGIN}/" />'
        f'<meta property="og:description" content="{desc}" />'
        '<meta property="og:site_name" content="Prowl" />'
        '<meta property="og:type" content="website" />' + CARD
    )


def sitemap(shares: list[int]) -> bytes:
    """The sitemap: the home page and the page of each project, by its own number."""
    urls = [f"{ORIGIN}/", *(url(s) for s in shares)]
    body = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>\n'.encode()
