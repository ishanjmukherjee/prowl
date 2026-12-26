"""The project pages and sitemap as HTML and XML, for search engines and
other readers that run no scripts.

The site is drawn by JavaScript, so its pages arrive as an empty shell. A
project's page (/p/NUMBER) arrives instead with the project written out in
plain HTML inside #root: its title, the disciplines it is filed under, each
of its records with its people, abstract and links, and the projects most
like it. It says only what the result on the site says, from search.public,
so it never shows a card's guesses as data. The app replaces it when it
runs, and a browser running scripts hides it till then (.no-script in
index.html), so a visitor never sees it. What a visitor sees till then is
the page as the app draws it, which a script puts in its place (Drawn).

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

import json
import re
import sqlite3
import threading
from html import escape
from pathlib import Path
from html.parser import HTMLParser

import preview
from pipeline.disciplines import DISCIPLINES

ORIGIN = "https://prowl.nu"
FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
PROJECTS = FRONTEND / "projects.jsonl"
AUTHOR, AUTHOR_URL = "Ishan Mukherjee", "https://ishanjmukherjee.github.io/"


def preview_tags(projects: int) -> str:
    """The tags naming the picture a shared link shows, for every page: the
    wordmark over a line saying what the site holds (see preview). Its address
    carries the number the line gives, so that a site that kept the picture
    for the old address fetches it again when the number changes."""
    return (
        f'<meta property="og:image" content="{ORIGIN}/card.png?projects={preview.shown(projects)}" />'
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
    """A record's heading: the stage of the project it was, and its own
    title where the page's differs from it, as the work was known then."""
    if own and own.casefold() != shown.casefold():
        what += f", as &ldquo;{escape(own)}&rdquo;"
    return f"<h2>{what}</h2>"


def record(x: dict, shown: str) -> str:
    """One of a project's records but a fellowship: the stage it was, its
    people, abstract and links."""
    tag = f"{TAG[x['source']]} {x['year']}"
    if x["kind"] == "grant":
        grant = x.get("grant") or ""
        what = f"Funded by {'an' if grant[:1] in 'AEIOU' else 'a'} {escape(grant)}, {escape(x['academic_year'])}" if x["source"] == "ay_urg" else f"Funded by {tag}"
        note = paragraph(x["note"][0].upper() + x["note"][1:]) if x.get("note") else ""
        return f"<section>{heading(what, x['title'], shown)}{by(x['students'], x['advisors'], 'Awarded to')}{note}{line(link(x['url'], 'Winners list'))}</section>"
    if x["kind"] in ("thesis", "paper"):
        what = f"{escape(x['department'])} honors thesis, {x['year']}" if x["kind"] == "thesis" else f"Published in NURJ {x['year']}"
        return (
            f"<section>{heading(what, x['title'], shown)}"
            f"{by(x['students'], x['advisors'])}{paragraph(x['abstract'])}"
            f"{line(link(x['pdf'], 'PDF'), link(x['url'], 'Source'))}</section>"
        )
    return "".join(
        f"<section>{heading(f'Presented at {tag}', e['title'], shown)}"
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
    yearly = ", ".join(f'<a href="/browse/{y}">{y}</a>' for y in years(r))
    return (
        f'<article class="no-script"><h1>{escape(shown)}</h1>'
        f"{line(f'Filed under {escape(filed)}.' if filed else '')}"
        # Newest first, under the title the work was last known by.
        + "".join(record(x, shown) for x in reversed(r["records"]) if x["kind"] != "fellowship")
        + (fellowships(fellows, shown) if fellows else "")
        + (f"<h2>Similar projects</h2><ul>{like}</ul>" if like else "")
        + f'<p>More projects of {yearly}, or <a href="/browse">every year</a>.</p>'
        + f'<p>This project as JSON: <a href="{api}">{api}</a>.</p></article>'
    )


class Drawn:
    """Pages as the app draws them, so that a visitor can read them before the
    app has come. The app's own components draw them, once when the site is
    built (frontend/scripts/draw.ts): the frame of a project's page, each
    project's card as its own page shows it and as others' show it among the
    projects like it, and the search page's frame, which says how many
    projects there are and shows the newest, as the script that shows it for
    the query in the address (frontend/src/search/frame.ts)."""

    def __init__(self, path: Path) -> None:
        # The server answers on several threads, which can't use one
        # connection at once.
        self.lock = threading.Lock()
        self.db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
        self.before, self.between, self.after = (html for (html,) in self.db.execute("SELECT html FROM frame ORDER BY rowid"))
        self.searches = dict(self.db.execute("SELECT projects, script FROM search"))

    def card(self, r: dict, look: str) -> str | None:
        found = self.db.execute(f"SELECT {look} FROM cards WHERE share = ?", (r["share"],)).fetchone()
        return found and found[0]

    def search(self, projects: int) -> str:
        """The script that shows the search page's frame, or nothing where it
        was drawn for another number of projects."""
        return self.searches.get(projects, "")

    def script(self, r: dict, similar: list[dict]) -> str:
        """The script that puts the drawn page in #root, in place of what
        project() wrote there for readers that run none, who are sent
        nothing twice as they pass over a script. It leaves the app what the
        page was drawn from, to take the page over as it stands, and notes
        the last button pressed till then. Nothing where a project isn't
        drawn, as when the index has changed since: the app then draws the
        page."""
        with self.lock:
            own, others = self.card(r, "open"), [self.card(s, "closed") for s in similar]
        if own is None or None in others:
            return ""
        html = self.before + own + (self.between if others else "") + "".join(others) + self.after
        drawn, html = (
            json.dumps(x, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
            for x in ({"project": r, "similar": similar}, html)
        )
        return (
            f'<script>window.drawn={drawn};document.getElementById("root").innerHTML={html};'
            'window.onclick=e=>{window.pressed=e.target.closest("#root button")}</script>'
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
        '<meta property="og:type" content="website" />' + preview_tags(len(projects))
    )


# Browse by year: a plain page for each year listing every project with a
# record from it, so that a crawler that starts at the home page reaches
# every project by links alone, without the sitemap or the app.

SEP = "\u2002·\u2002"  # between the links of a year's step
WORDMARK = FRONTEND / "src" / "wordmark.json"
# The parts of a year's page, in order, and the sources each holds. A project
# goes under the first part one of its records from that year belongs to.
PARTS = [
    ("Research grants", ("surg", "ay_urg")),
    ("Expo and Symposium posters", ("expo", "symposium")),
    ("Honors theses", ("theses",)),
    ("NURJ papers", ("nurj",)),
    ("Leopold fellowships", ("leopold",)),
]


def years(r: dict) -> list[int]:
    """The years a project has a record from, newest first."""
    return sorted({x["year"] for x in r["records"]}, reverse=True)


def tags(r: dict, year: int | None = None) -> str:
    """A project's tags as a result shows them, each a link to its year's
    page but those of the year being shown."""

    def tag(look: str, label: str, y: int) -> str:
        if y == year:
            return f'<span class="tag {look}">{escape(label)}</span>'
        return f'<a class="tag {look}" href="/browse/{y}">{escape(label)}</a>'

    rs = r["records"]
    fellowships = sorted(x["year"] for x in rs if x["kind"] == "fellowship")
    # One tag a stage, in the order the project went through them (see
    # search.public), as the site's.
    out: dict[tuple, str] = {}
    for x in rs:
        if x["kind"] == "grant":
            out[(x["id"],)] = tag("surg", f"{TAG[x['source']]} {x['year']}", x["year"])
        elif x["kind"] == "presentation":
            out.setdefault((x["source"], x["year"]), tag("expo", f"{TAG[x['source']]} {x['year']}", x["year"]))
        elif x["kind"] == "thesis":
            out.setdefault(("thesis", x["year"]), tag("thesis", f"Thesis {x['year']}", x["year"]))
        elif x["kind"] == "paper":
            out[(x["id"],)] = tag("nurj", f"NURJ {x['year']}", x["year"])
        else:
            first, last = fellowships[0], fellowships[-1]
            out.setdefault(("leopold",), tag("leopold", f"Leopold {first}–{str(last + 1)[2:]}", first if year not in fellowships else year))
    return f'<div class="tags">{"<span class=\"then\" aria-hidden=\"true\">&rarr;</span>".join(out.values())}</div>'


def once(people: list[str]) -> list[str]:
    """Names with each person once, where a grant and its poster write one
    name two ways ("Jason D. Weckstein", "Jason Weckstein"): by first and
    last name, so a middle name or initial doesn't count."""
    seen, out = set(), []
    for n in people:
        words = n.replace(".", "").casefold().split()
        key = (words[0], words[-1]) if words else n
        if key not in seen:
            seen.add(key)
            out.append(n)
    return out


def byline(r: dict) -> str:
    """Who a project is by, as a result's byline says it."""
    rs = r["records"]
    people = [n for x in rs if x["kind"] != "fellowship" for n in x.get("students") or [n for e in x.get("listings", []) for n in e["presenters"]]]
    advisors = [a for x in rs if x["kind"] != "fellowship" for a in x.get("advisors") or [a for e in x.get("listings", []) for a in e["advisors"]]]
    people, advisors = once(people), once(advisors)
    if people:
        return names(people) + (f", advised by {names(advisors)}" if advisors else "")
    faculty = list(dict.fromkeys(a for x in rs for a in x["advisors"]))
    return f"Faculty project of {names(faculty)}, assisted by Leopold Fellows" if faculty else ""


def entry(r: dict, year: int) -> str:
    shown = title(r)
    named = escape(shown) if r["title"] else f'<span class="untitled">{escape(shown)}</span>'
    who = byline(r)
    return (
        f'<article class="result">{tags(r, year)}<h2><a href="/p/{r["share"]}">{named}</a></h2>'
        + (f'<p class="people">{escape(who)}</p>' if who else "")
        + "</article>"
    )


def chrome(heading: str, body: str) -> str:
    """A browse page's header, heading, body and footer, as the app draws
    its own: the wordmark linking home, and who built the site."""
    mark = json.loads(WORDMARK.read_text())
    wordmark = f'<svg class="wordmark" viewBox="0 0 {mark["width"]} {mark["height"]}" role="img" aria-label="Prowl"><path d="{mark["path"]}" fill-rule="evenodd" /></svg>'
    return (
        f'<div class="page browse"><header><h1><a href="/">{wordmark}</a></h1></header>'
        f'<main><h2 class="heading">{heading}</h2>{body}</main>'
        '<footer class="credit">Built by <a href="https://ishanjmukherjee.github.io/" target="_blank" rel="noopener">Ishan Mukherjee</a></footer></div>'
    )


def browse(projects: list[dict]) -> dict[str, tuple[str, str, str]]:
    """Every browse page by its path: /browse, listing the years, and
    /browse/YEAR for each, as (title, description, body)."""
    by_year: dict[int, list[dict]] = {}
    for r in projects:
        for y in years(r):
            by_year.setdefault(y, []).append(r)
    all_years = sorted(by_year, reverse=True)
    pages = {}
    listed = "".join(f'<li><a href="/browse/{y}">{y}</a> <span>{len(by_year[y]):,}</span></li>' for y in all_years)
    pages["/browse"] = (
        "Browse by year",
        f"Every Northwestern undergraduate research project in Prowl, {all_years[-1]} to {all_years[0]}, by year.",
        chrome(
            "Browse by year",
            f'<p class="lede">Every project in Prowl, by the years its grants, posters, theses, papers and fellowships are from.</p><ul class="years">{listed}</ul>',
        ),
    )
    for i, y in enumerate(all_years):
        newer, older = (all_years[i - 1] if i else None), (all_years[i + 1] if i + 1 < len(all_years) else None)
        step = SEP.join(
            filter(None, [f'<a href="/browse/{newer}">{newer}</a>' if newer else "", '<a href="/browse">All years</a>', f'<a href="/browse/{older}">{older}</a>' if older else ""])
        )
        parts = []
        placed: set[int] = set()
        for name, sources in PARTS:
            here = [r for r in by_year[y] if r["share"] not in placed and any(x["year"] == y and x["source"] in sources for x in r["records"])]
            placed |= {r["share"] for r in here}
            if here:
                here.sort(key=lambda r: re.sub(r"^\W+", "", title(r)).casefold())
                parts.append(f'<h3 class="section">{name} <span>{len(here):,}</span></h3>' + "".join(entry(r, y) for r in here))
        n = len(by_year[y])
        pages[f"/browse/{y}"] = (
            f"Projects of {y}",
            f"{n:,} Northwestern undergraduate research {'project' if n == 1 else 'projects'} with a record from {y}: grants, posters, theses, papers and fellowships.",
            chrome(f"Projects of {y}", f'<p class="step">{step}</p>{"".join(parts)}<p class="step">{step}</p>'),
        )
    return pages


def sitemap(shares: list[int], browsing: list[str]) -> bytes:
    """The sitemap: the home page, the browse pages and the page of each
    project, by its own number."""
    urls = [f"{ORIGIN}/", *(f"{ORIGIN}{b}" for b in browsing), *(url(s) for s in shares)]
    body = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>\n'.encode()


def main() -> None:
    """Write every project, as search.public gives it and in the order a
    search for everything does, for the frontend's npm run draw (see Drawn)."""
    import corpus
    import search

    PROJECTS.parent.mkdir(exist_ok=True)  # the image has it only later
    projects = corpus.load().projects
    with PROJECTS.open("w") as f:
        for i in search.browse_orders(projects)[frozenset()]:
            f.write(json.dumps(search.public(projects[i]), ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
