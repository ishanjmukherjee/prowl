"""HTTP API for project search.

- GET /api/search?q=...&source=grants|expo|theses|nurj|leopold&from=YEAR&to=YEAR&discipline=ID&sort=recent&n=10&offset=0
  is the search for agents, which /llms.txt describes. It returns {"total":
  int, "results": [...]}, each result a short summary of a project (see
  brief) and the total first, so that an agent that reads only the start of
  the answer has it. discipline also takes an area's id
  (pipeline.disciplines.AREAS), for any discipline of the area. The rest is
  as in the site's search, below. It is kept small on purpose, and so is
  /llms.txt, which leaves out the site's search and more: see "Crawlers and
  agents" in AGENTS.md before adding to either.
- GET /api/site/search?q=...&source=surg|ay_urg|expo|theses|nurj|leopold&from=YEAR&to=YEAR&discipline=ID&area=AREA&n=20&offset=0&all=1&sort=recent&verbatim=1
  is the site's own search, left out of /llms.txt on purpose. It returns {"results": [...], "total": int, "weaker": int, "disciplines": [...], "counts":
  {...}, "filed": [...], "read": [...]}, each result
  as search.public describes it, with "named": the names printed on it that
  the query names a person by (search.Index.named), for the site to mark; "total" counts the matches at every offset.
  A query's matches are the projects likely to be relevant to it
  (search.Index.relevance), and "weaker" counts the further projects it
  ranks that the filters keep; with all=1 they follow the matches, each
  part in its ranked order, and "total" counts both. sort=recent puts a
  query's matches, and its weaker matches after them, newest first
  (search.Index.search's newest_first); the default is relevance.
  An empty or missing q browses all projects, most recent first. source may
  be given more than once and keeps the projects any of them has a record of,
  and source=grants, in either search, is surg and ay_urg both;
  discipline, likewise, keeps the projects filed under any of them;
  area, also more than once, is a choice a project meets by being filed
  under any discipline of the area (pipeline.disciplines.AREAS), and a
  discipline of an area that is given is not a choice of its own; with two
  choices or more the projects that meet them all come first, and "filed"
  is {"of", "all", "any"}, how many choices there are and how many projects
  are in each part (see search.parts), and otherwise null;
  "disciplines" is the ids of those to offer as filters, the likeliest first,
  which doesn't change with the ones chosen (see search);
  "counts" is {"sources": {...}, "disciplines": {...}}, how many projects
  would match with each alone chosen of its kind (see search.SearchPage);
  "read" is [{"typed", "as"}, ...], the words of q that no project uses and
  that were matched as another word (search.Index.readings), or, with
  verbatim=1, that would have been: it matches every word as typed.
- GET /api/project/NUMBER returns {"project": ..., "similar": [...]} for the
  project a share number leads to (see pipeline.share_ids), or 404.
- GET /api/names returns {"names": [[name, alone, whole], ...]}, the names
  the search box completes, likeliest first, each with how many letters of
  its first word must be typed before that word alone is completed (null for
  never), and whether that word typed whole starts a completion (see
  people.People.completions). It changes only with the index, so browsers
  may keep it for a day.
- GET /api/health returns {"ok": true} once the index is loaded, with the
  commit it runs and, as voyage, whether queries are being embedded with the
  index's model: "ok", "off" without a key, or what is wrong.
- POST /api/event takes a browser's report of what a visitor did with a
  result, or of what became of the feedback question (see querylog.report),
  and always answers 204.
- POST /api/feedback takes a part of a response to the feedback form (see
  feedback) and answers 204 once it is stored, 400 if it is not one, 429
  when too many are arriving, or 503 if it could not be stored.
- GET /feedback serves a page of the responses to the feedback form
  (feedback.html), and GET /feedback/responses the responses it shows, as
  {"responses": [...], "limit": int}: the newest, newest first (see
  feedback.Feedback.latest). Both want HTTP Basic authentication whose
  password is the FEEDBACK_KEY environment variable, under any username, and
  answer 404 where it is not set, so nothing is served without one.
- GET /analytics serves a page of how the site is used (analytics.html), and
  GET /analytics/summary?range=day|week|month|all&internal=1&page=N the
  numbers it shows (see analytics.summarize), under the same password.
  internal=1 counts the site's own testing too; page picks which
  analytics.PAGE of visits are replayed, newest first.
- GET /p/NUMBER serves the frontend's page with the project's title, a
  description, its canonical address and the site's card in its head, for
  link previews and search engines, and in its body the project written out for readers that
  run no scripts, and as the app draws it for those that do (see prerender).
- GET /browse lists the years Prowl has projects from, and GET /browse/YEAR
  every project with a record from that year, as plain pages without the
  app, so that a crawler reaches every project by links from the home page
  (see prerender.browse).
- GET /sitemap.xml lists the home page, the browse pages and every
  project's page (see prerender.sitemap).
- GET /card.png serves the picture a shared link shows, drawn when the
  server starts with the number of projects in the index (see preview).
- GET / serves the frontend's page with the number of projects in the index
  in its head, which the page's opening sentence gives, and a description of
  the site and its card for search results and link previews (see
  prerender.home).
- GET / and GET /p/NUMBER answer a request that asks for Markdown before
  HTML (Accept: text/markdown), as an agent's fetch can: / with /llms.txt,
  and /p/NUMBER with the project as Markdown (see
  prerender.project_markdown).
- GET /.well-known/llms.txt serves /llms.txt, which says how to use the
  API, where agents also look for it.
- Everything else serves the built frontend from frontend/dist, when it
  exists; in development the Vite dev server serves it instead. Its page
  links /llms.txt in its head and points to it in text that only a reader
  running no scripts sees, and a project's page points to its JSON too.

A 404 also says where Prowl's data is, for agents that guess at addresses.

The pages, the sitemap and the files answer HEAD as they answer GET, without
the body, since link checkers ask that way whether an address leads anywhere.
FastAPI, unlike Starlette, does not do that by itself. The API doesn't answer
HEAD, as a search or a project asked for so would be logged.

Searches, project page loads and those reports go to the query log (see
querylog), with the X-Visit, X-Seq, X-Shown, X-Cause and X-Internal headers
the frontend sends, and what the request says of its visitor: its address,
Cloudflare's X-Edge-* headers and the browser's X-Client (see visitors).

Answers are compressed with gzip for a client that takes it, except the
frontend's files (see Gzip).

Requests for www.prowl.nu and the service's Railway address are redirected
permanently to the same path and query on prowl.nu, the site's one canonical
host.

Usage: uv run uvicorn app:app [--reload]
"""

import base64
import gzip
import json
import os
import re
import secrets
import time
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

import analytics
import archive
import brief
import feedback
import prerender
import preview
import query_vectors
import querylog
import search
import visitors
from pipeline.disciplines import AREAS, IDS

FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend" / "dist"
DRAWN = prerender.FRONTEND / "drawn.db"
FEEDBACK_PAGE = Path(__file__).with_name("feedback.html")
ANALYTICS_PAGE = Path(__file__).with_name("analytics.html")
SITE = "Prowl"
CANONICAL_HOST = "prowl.nu"
REDIRECTED_HOSTS = {"www.prowl.nu", "web-production-b5a13.up.railway.app"}
CAUSES = ("load", "type", "name", "complete", "example", "filter", "page", "back", "weaker", "sort", "verbatim", "spelling")
INDEX_MAX_AGE = 24 * 60 * 60  # what changes only with the index may be kept a day
MAX_REPORT = 2000  # bytes of a browser's report; they run to about 300
# The addresses the frontend's files are served at.
FILES = {f"/{f.relative_to(FRONTEND_DIR)}" for f in FRONTEND_DIR.rglob("*") if f.is_file()} | {"/.well-known/llms.txt"}
# The app's script, by which a page open since before a deploy learns that the
# app has changed (see changed in frontend/src/api/request.ts).
APP = next((f for f in FILES if re.fullmatch(r"/assets/index-[\w-]+\.js", f)), None)
# The secret Cloudflare's Transform Rule sends, which says a request came
# through Cloudflare (see visitors).
EDGE_KEY = os.environ.get("EDGE_KEY")


def weights(header: str) -> dict[str, float]:
    """What an Accept or Accept-Encoding header names, in lower case, each
    with its weight: 1 where it gives none, and 0, which refuses it, where
    it can't be read."""
    q = {}
    for part in header.split(","):
        name, *params = (x.strip() for x in part.split(";"))
        weight = next((x[2:] for x in params if x.startswith("q=")), "1")
        try:
            q[name.lower()] = float(weight)
        except ValueError:
            q[name.lower()] = 0.0
    return q


class Gzip(GZipMiddleware):
    """Starlette's compression, which leaves alone what is short or already
    compressed. It reads any Accept-Encoding that names gzip as asking for
    it, so one that refuses it (gzip;q=0) is taken off the request, for the
    routes as well (see Fixed).

    The frontend's files go around it: their ETags, lengths and ranges are of
    their plain bytes, and a client that hangs up before a file's first
    compressed piece would raise an error, as its headers wait for that
    piece."""

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and scope["path"] in FILES:
            return await self.app(scope, receive, send)
        if scope["type"] == "http" and not weights(Headers(scope=scope).get("accept-encoding", "")).get("gzip"):
            scope = scope | {"headers": [(k, v) for k, v in scope["headers"] if k != b"accept-encoding"]}
        await super().__call__(scope, receive, send)


class Fixed:
    """A body that changes only with the index, compressed once, when the
    server starts. A request that names gzip here takes it: Gzip has taken
    the header off any that refuses it."""

    def __init__(self, body: bytes, media_type: str):
        self.plain, self.packed, self.media_type = body, gzip.compress(body), media_type

    def answer(self, request: Request) -> Response:
        headers = {"Cache-Control": f"public, max-age={INDEX_MAX_AGE}", "Vary": "Accept-Encoding"}
        if "gzip" in request.headers.get("accept-encoding", ""):
            return Response(self.packed, media_type=self.media_type, headers=headers | {"Content-Encoding": "gzip"})
        return Response(self.plain, media_type=self.media_type, headers=headers)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.index = index = search.Index.load()
    # Loads the query model that runs here, which a search falls back on, and
    # spares the first visitor what a first search costs.
    index.search("undergraduate research")
    index.dense.large = app.state.large = query_vectors.from_env()
    index.kept_scores.cache_clear()
    projects = index.corpus.projects
    app.state.known = {r["id"] for p in projects for r in p["records"]} | {e["id"] for p in projects for e in p["entries"]}
    # A project by the id of any of its records and listings, as events name it.
    app.state.owner = {id: p for p in projects for id in [r["id"] for r in p["records"]] + [e["id"] for e in p["entries"]]}
    app.state.names = Fixed(json.dumps({"names": index.people.completions}, separators=(",", ":")).encode(), "application/json")
    app.state.browse = prerender.browse([search.public(p) for p in projects])
    app.state.sitemap = Fixed(prerender.sitemap([p["share"] for p in projects], list(app.state.browse)), "application/xml")
    app.state.home = prerender.home(projects)
    app.state.preview_tags = prerender.preview_tags(len(projects))
    # The site's font comes with the frontend's install, which a checkout
    # that runs only the API may not have.
    app.state.card = preview.draw(len(projects)) if preview.FONT.exists() else None
    app.state.log = querylog.QueryLog()
    archiver = archive.Archiver()
    app.state.feedback = feedback.Feedback()
    yield
    archiver.close()
    app.state.log.close()


app = FastAPI(lifespan=lifespan)
# Added before canonical_host, so that it runs inside it: a response that has
# been through an http middleware arrives in pieces, without a length, and
# even a short one would be compressed.
app.add_middleware(Gzip, compresslevel=4, thread_minimum_size=16 * 1024)


@app.middleware("http")
async def canonical_host(request: Request, call_next):
    if request.headers.get("host", "").split(":")[0].lower() in REDIRECTED_HOSTS:
        return RedirectResponse(str(request.url.replace(scheme="https", netloc=CANONICAL_HOST)), status_code=301)
    response = await call_next(request)
    # A page asks for the Client Hints its requests then carry (see visitors).
    if response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Accept-CH"] = visitors.ACCEPT_CH
    if APP and request.url.path.startswith("/api/"):
        response.headers["X-App"] = APP
    return response


@app.exception_handler(StarletteHTTPException)
async def not_found(request: Request, exc: StarletteHTTPException) -> Response:
    """Answers as FastAPI does, but a 404 also says where Prowl's data is,
    for agents and scripts that guess at addresses (/api/projects,
    /search)."""
    if exc.status_code != 404:
        return await http_exception_handler(request, exc)
    see = "Prowl's data is served as JSON at /api/search; /llms.txt says how to use it."
    return JSONResponse({"detail": exc.detail, "see": see}, status_code=404, headers=exc.headers)


def visitor(request: Request, sent: str | None = None) -> dict:
    """What a request says of its visitor (see visitors.request)."""
    return visitors.request(request.headers, request.client and request.client.host, EDGE_KEY, sent)


def log(request: Request, kind: str, data: dict) -> None:
    """Add what a request did to the query log, with the visit its headers
    name, unless the page sent it ahead of its visitor (see querylog)."""
    headers = request.headers
    if headers.get("x-cause") == "ahead":
        return
    visit = querylog.visit(headers.get("x-visit"))
    app.state.log.put(visit, kind, headers.get("x-internal") == "1", headers.get("user-agent"), data, visitor(request))


Words = Annotated[str, Query(max_length=2000)]
Sources = Annotated[list[Literal[(*search.FILTERS, *search.TOGETHER)]] | None, Query()]
From = Annotated[int | None, Query(alias="from")]
To = Annotated[int | None, Query(alias="to")]
Sort = Literal["relevance", "recent"]
Count = Annotated[int, Query(ge=1, le=50)]
Offset = Annotated[int, Query(ge=0)]


def find(
    request: Request,
    q: str,
    source: list[str] | None,
    year_from: int | None,
    year_to: int | None,
    discipline: list[str] | None,
    area: list[str] | None,
    n: int,
    offset: int,
    sort: str,
    with_weaker: bool = False,
    verbatim: bool = False,
) -> search.SearchPage:
    """Run a search and log it."""
    years = None if year_from is None and year_to is None else (year_from or 0, year_to or 9999)
    start = time.perf_counter()
    areas = tuple(dict.fromkeys(area or ()))
    covered = {d for a in areas for d in AREAS[a]}
    choices = (*((d,) for d in dict.fromkeys(discipline or ()) if d not in covered), *(tuple(AREAS[a]) for a in areas))
    chosen = tuple(d for choice in choices for d in choice)
    sources = tuple(dict.fromkeys(f for s in source or () for f in search.TOGETHER.get(s, (s,))))
    found = app.state.index.search(q, sources, years, n, offset, choices, mode=search.Mode.WITH_WEAKER if with_weaker else search.Mode.RELEVANT, newest_first=sort == "recent", verbatim=verbatim)
    cause = request.headers.get("x-cause")
    log(request, "search", {
        "q": q.replace("\x00", ""),  # Postgres refuses JSON holding a NUL
        "source": list(sources),
        "from": year_from,
        "to": year_to,
        "discipline": list(chosen),
        "n": n,
        "offset": offset,
        "total": found.total,
        "weaker": found.weaker,
        "all": with_weaker,
        "sort": sort,
        "verbatim": verbatim,
        "results": [p["id"] for p in found.results],
        "ms": round((time.perf_counter() - start) * 1000),
        "seq": querylog.number(request.headers.get("x-seq")),
        "shown": querylog.number(request.headers.get("x-shown")),
        "cause": cause if cause in CAUSES else None,
    })
    return found


@app.get("/api/search")
def search_projects(
    request: Request,
    q: Words = "",
    source: Sources = None,
    year_from: From = None,
    year_to: To = None,
    discipline: Annotated[list[Literal[(*IDS, *AREAS)]] | None, Query()] = None,
    sort: Sort = "relevance",
    n: Count = 10,
    offset: Offset = 0,
) -> dict:
    chosen = discipline or []
    found = find(request, q, source, year_from, year_to, [d for d in chosen if d not in AREAS], [d for d in chosen if d in AREAS], n, offset, sort)
    return {"total": found.total, "results": [brief.brief(p) for p in found.results]}


@app.get("/api/site/search")
def site_search(
    request: Request,
    q: Words = "",
    source: Sources = None,
    year_from: From = None,
    year_to: To = None,
    discipline: Annotated[list[Literal[tuple(IDS)]] | None, Query()] = None,
    area: Annotated[list[Literal[tuple(AREAS)]] | None, Query()] = None,
    n: Count = 20,
    offset: Offset = 0,
    with_weaker: Annotated[bool, Query(alias="all")] = False,
    sort: Sort = "relevance",
    verbatim: bool = False,
) -> dict:
    found = find(request, q, source, year_from, year_to, discipline, area, n, offset, sort, with_weaker, verbatim)
    named = app.state.index.named(q, verbatim) if q.strip() else {}
    return {
        "results": [search.public(p) | {"named": named.get(p["id"], [])} for p in found.results],
        "total": found.total,
        "weaker": found.weaker,
        "disciplines": found.disciplines,
        "counts": found.counts,
        "filed": found.filed,
        "read": [{"typed": w, "as": r} for w, r in app.state.index.readings(q)],
    }


@app.get("/api/names")
def names(request: Request) -> Response:
    return app.state.names.answer(request)


@app.get("/api/project/{number}")
def project(request: Request, number: int) -> dict:
    p = app.state.index.corpus.project(number)
    similar = app.state.index.similar(p) if p else []
    log(request, "project", {"number": number, "project": p and p["id"], "similar": [x["id"] for x in similar]})
    if p is None:
        raise HTTPException(404, "No project has this number.")
    return {"project": search.public(p), "similar": [search.public(x) for x in similar]}


@app.post("/api/event", status_code=204)
async def event(request: Request) -> Response:
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_REPORT:
            return Response(status_code=204)
    if (found := querylog.report(body, app.state.known)) and app.state.log.allow_report():
        visit, kind, internal, data, sent = found
        app.state.log.put(visit, kind, internal, request.headers.get("user-agent"), data, visitor(request, sent))
    return Response(status_code=204)


@app.post("/api/feedback", status_code=204)
async def give_feedback(request: Request) -> Response:
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > feedback.MAX_BODY:
            return Response(status_code=400)
    part = feedback.parse(body)
    if part is None:
        return Response(status_code=400)
    store = app.state.feedback
    if not store.allow(len(body)):
        return Response(status_code=429)
    # A script that filled the trap is told what a visitor would be.
    if part is feedback.SPAM:
        return Response(status_code=204)
    stored = await run_in_threadpool(store.write, part, request.headers.get("user-agent"))
    app.state.log.seen(part["visit"], visitor(request))
    return Response(status_code=204 if stored else 503)


def description(r: dict) -> str:
    """A link preview's description: the start of the first abstract (a
    poster's, else a thesis's or paper's), or who won a title-only grant or
    wrote a title-only thesis. A faculty project's is whose it is and which
    Leopold Fellows assisted, not what the faculty member wrote in offering
    it, which reads as a call for an assistant."""
    listings = sorted((e for x in r["records"] for e in x.get("listings", [])), key=lambda e: e["id"])
    abstracts = [e["abstract"] for e in listings] + [x["abstract"] for x in r["records"] if x.get("abstract") and x["kind"] != "fellowship"]
    if abstracts:
        return brief.excerpt(abstracts[0])

    def names(people: list[str]) -> str:
        return " and ".join(people) if len(people) <= 2 else f"{', '.join(people[:-1])}, and {people[-1]}"

    if grant := next((x for x in r["records"] if x["kind"] == "grant"), None):
        return f"{'AY URG' if grant['source'] == 'ay_urg' else 'SURG'} {grant['year']} grant awarded to {names(grant['students'])}."
    if fellowships := [x for x in r["records"] if x["kind"] == "fellowship"]:
        fellows = list(dict.fromkeys(name for x in fellowships for name in x["students"]))
        first, last = fellowships[0]["academic_year"], fellowships[-1]["academic_year"]
        when = first if first == last else f"{first} to {last}"
        who = f"Leopold Fellow{'s' if len(fellows) > 1 else ''} {names(fellows)}" if len(fellows) <= 3 else f"{len(fellows)} Leopold Fellows"
        return f"{names(fellowships[-1]['advisors'])}'s research, assisted by {who}, {when}."
    x = next(x for x in r["records"] if x["kind"] in ("thesis", "paper"))
    what = f"{x['department']} honors thesis" if x["kind"] == "thesis" else "NURJ paper"
    return f"{what} by {names(x['students'])}, {x['year']}."


PRIVATE = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex"}


def refusal(request: Request) -> Response | None:
    """The answer to a request that may not read the feedback, or None for
    one that may: one giving FEEDBACK_KEY as its Basic password."""
    key = os.environ.get("FEEDBACK_KEY")
    if not key:
        return Response(status_code=404)
    scheme, _, given = request.headers.get("authorization", "").partition(" ")
    password = None
    if scheme.lower() == "basic":
        try:
            password = base64.b64decode(given, validate=True).decode().partition(":")[2]
        except ValueError:
            pass
    if password is None or not secrets.compare_digest(password.encode(), key.encode()):
        return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Prowl feedback", charset="UTF-8"'})
    return None


@app.get("/feedback")
def feedback_page(request: Request) -> Response:
    return refusal(request) or HTMLResponse(FEEDBACK_PAGE.read_text(), headers=PRIVATE)


@app.get("/feedback/responses")
def feedback_responses(request: Request) -> Response:
    if refused := refusal(request):
        return refused
    responses = app.state.feedback.latest()
    if responses is None:
        return Response(status_code=503, headers=PRIVATE)
    return JSONResponse({"responses": responses, "limit": feedback.LATEST}, headers=PRIVATE)


def named(id) -> dict | None:
    """The title and share number of the project an event names, as the
    frontend shows a project whose sources print no title."""
    p = app.state.owner.get(id)
    if p is None:
        return None
    title = p["title"] or (f"Untitled Project: {p['made_title']}" if p["made_title"] else "Untitled Project")
    return {"title": title, "number": p["share"]}


@app.get("/analytics")
def analytics_page(request: Request) -> Response:
    return refusal(request) or HTMLResponse(ANALYTICS_PAGE.read_text(), headers=PRIVATE)


@app.get("/analytics/summary")
def analytics_summary(
    request: Request, span: Annotated[Literal["day", "week", "month", "all"], Query(alias="range")] = "week", internal: bool = False, page: Annotated[int, Query(ge=1)] = 1
) -> Response:
    if refused := refusal(request):
        return refused
    counted = analytics.summary(span, internal, named, page)
    if counted is None:
        return Response(status_code=503, headers=PRIVATE)
    return JSONResponse(counted, headers=PRIVATE)


@app.head("/sitemap.xml", include_in_schema=False)
@app.get("/sitemap.xml", include_in_schema=False)
def sitemap(request: Request) -> Response:
    return app.state.sitemap.answer(request)


@app.head("/card.png", include_in_schema=False)
@app.get("/card.png", include_in_schema=False)
def card() -> Response:
    if app.state.card is None:
        return Response(status_code=404)
    return Response(app.state.card, media_type="image/png", headers={"Cache-Control": f"public, max-age={INDEX_MAX_AGE}"})


@app.get("/api/health")
def health() -> dict:
    # The commit Railway built this container from, to tell when a deploy is
    # serving (bench_live.py compares one deploy with the one before).
    large = getattr(app.state, "large", None)
    return {"ok": True, "commit": os.environ.get("RAILWAY_GIT_COMMIT_SHA"), "voyage": large.state() if large else "off"}


class Assets(StaticFiles):
    """The frontend's scripts, styles and fonts. The build puts a hash of
    what is in each in its name, so a browser may keep one for good rather
    than ask on a later visit whether it has changed."""

    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


if FRONTEND_DIR.exists():
    page = (FRONTEND_DIR / "index.html").read_text()

    llms = (FRONTEND_DIR / "llms.txt").read_text()
    drawn = prerender.Drawn(DRAWN) if DRAWN.exists() else None
    # A drawn page is read as soon as its styles come, so it asks for the font
    # with them, not after, and is seldom seen in another first.
    font = next(FRONTEND_DIR.glob("assets/instrument-sans-latin-wght-normal-*.woff2")).name
    font_tag = f'<link rel="preload" as="font" type="font/woff2" crossorigin href="/assets/{font}" />'
    # A page's answer depends on Accept, so caches keep the two apart.
    VARY = {"Vary": "Accept"}

    def wants_markdown(request: Request) -> bool:
        """Whether the request asks for Markdown before HTML, as an agent's
        fetch can (Accept: text/markdown). A browser never names it."""
        q = weights(request.headers.get("accept", ""))
        return q.get("text/markdown", 0) > 0 and q["text/markdown"] >= q.get("text/html", 0)

    def markdown(text: str, status_code: int = 200) -> Response:
        return Response(text, status_code=status_code, media_type="text/markdown; charset=utf-8", headers=VARY)

    @app.head("/p/{number}", include_in_schema=False)
    @app.get("/p/{number}", response_class=HTMLResponse)
    def project_page(number: str, request: Request) -> Response:
        p = app.state.index.corpus.project(int(number)) if number.isdigit() else None
        if p is None:
            if wants_markdown(request):
                return markdown(f"# No such project\n\nNo project goes by {number}. To search Prowl, read {prerender.ORIGIN}/llms.txt.\n", 404)
            return HTMLResponse(page, status_code=404, headers=VARY)
        r = search.public(p)
        similar = [search.public(s) for s in app.state.index.similar(p)]
        if wants_markdown(request):
            return markdown(prerender.project_markdown(r, similar))
        name = prerender.title(r)
        title, desc = escape(f"{name} — {SITE}"), escape(description(r))
        # A project reached by another of its numbers names its own page.
        canonical = prerender.url(r["share"])
        head = (
            f'<link rel="canonical" href="{canonical}" />'
            f'<meta name="description" content="{desc}" />'
            f'<meta property="og:title" content="{escape(name)}" />'
            f'<meta property="og:url" content="{canonical}" />'
            f'<meta property="og:description" content="{desc}" />'
            f'<meta property="og:site_name" content="{SITE}" />'
            f'<meta property="og:type" content="article" />' + app.state.preview_tags
        )
        body = prerender.project(r, similar)
        html = page.replace(f"<title>{SITE}</title>", f"<title>{title}</title>{head}").replace('<div id="root">', f'<div id="root">{body}', 1)
        if drawn:
            html = html.replace("</title>", f"</title>{font_tag}", 1).replace("</body>", f"{drawn.script(r, similar)}</body>")
        return HTMLResponse(html, headers=VARY)

    @app.head("/", include_in_schema=False)
    @app.get("/", response_class=HTMLResponse)
    def search_page(request: Request) -> Response:
        if wants_markdown(request):
            return markdown(llms)
        held = f'<meta name="projects" content="{len(app.state.index.corpus.projects)}" /><link rel="canonical" href="{prerender.ORIGIN}/" />{app.state.home}'
        return HTMLResponse(page.replace("<title>", f"{held}<title>", 1), headers=VARY)

    # A browse page is the page's shell without its scripts, which would make
    # a search and draw it over the list: its head, less those but with the
    # description of the site, the site's styles, and the list.
    shell = re.sub(r'<script(?! type="application/ld\+json").*?</script>\s*', "", page, flags=re.S)
    shell = re.sub(r'<div id="root">.*?</div>', '<div id="root">{body}</div>', shell, count=1, flags=re.S)

    @app.head("/browse", include_in_schema=False)
    @app.head("/browse/{year}", include_in_schema=False)
    @app.get("/browse", response_class=HTMLResponse)
    @app.get("/browse/{year}", response_class=HTMLResponse)
    def browse_page(year: str | None = None) -> Response:
        found = app.state.browse.get(f"/browse/{year}" if year else "/browse")
        if found is None:
            return HTMLResponse(page, status_code=404)
        name, desc, body = found
        canonical = f"{prerender.ORIGIN}/browse" + (f"/{year}" if year else "")
        head = (
            f'<link rel="canonical" href="{canonical}" />'
            f'<meta name="description" content="{escape(desc)}" />'
            f'<meta property="og:title" content="{escape(name)} — {SITE}" />'
            f'<meta property="og:url" content="{canonical}" />'
            f'<meta property="og:description" content="{escape(desc)}" />'
            f'<meta property="og:site_name" content="{SITE}" />'
            f'<meta property="og:type" content="website" />' + app.state.preview_tags
        )
        html = shell.replace(f"<title>{SITE}</title>", f"<title>{escape(name)} — {SITE}</title>{head}").replace("{body}", body)
        return HTMLResponse(html, headers={"Cache-Control": f"public, max-age={INDEX_MAX_AGE}"})

    # Agents also look for it here.
    @app.head("/.well-known/llms.txt", include_in_schema=False)
    @app.get("/.well-known/llms.txt", include_in_schema=False)
    def well_known_llms() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "llms.txt")

    app.mount("/assets", Assets(directory=FRONTEND_DIR / "assets"))
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True))
