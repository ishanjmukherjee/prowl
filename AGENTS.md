# Prowl

Decades of Northwestern undergraduate research, searchable at prowl.nu: [SURG](https://undergradresearch.northwestern.edu/funding/surg/) and Academic Year URG grants, [Expo](https://undergradresearch.northwestern.edu/share/expo/) and Symposium posters, honors theses, NURJ papers and Leopold fellowships, from 1980 to 2026. Search by topic, method, field or person.

## Raw data

Every source is saved as fetched under `data/raw/<source>/`, which Git LFS stores, and the pipeline reads only those files, never the sites they came from: live pages, Wayback Machine captures and Common Crawl records can all disappear. The scripts that download them (`backend/pipeline/fetch_*.py` and `scrape_*.py`) skip every file already saved, pin the captures they use, and save the Wayback listings they pick captures from, so rerunning one without `--refresh` makes no request. Most sources have a `manifest.jsonl` giving each file's original URL, capture timestamp and SHA-256 (see `backend/pipeline/download.py`).

Each source's parser writes what it reads to `data/records/<source>.jsonl` (SURG grants, Expo and Symposium posters, theses and NURJ papers), all in one shape: one record per piece of work, with its people, abstract, full text where the source has it, and where to check it. The stages after parsing read only these files. `backend/pipeline/records.py` describes the shape.

Clones skip `data/raw/` and `data/pdfs/` (see `.lfsconfig`), so a clone downloads about 140 MB of history and the 265 MB search index, `data/index/vectors.npy`. Fetch a source with `git lfs pull -I "data/raw/<source>/**" -X ""`, and the hosted PDFs, which `upload_files.py` needs, with `git lfs pull -I "data/pdfs/**" -X ""`. A clone that will not run search can skip the index too: `GIT_LFS_SKIP_SMUDGE=1 git clone ...`, then `git lfs pull -I data/index/vectors.npy` when it is wanted.

Material that is not public stays out of this repository, in private repositories also stored in Git LFS:

- [`mmss-papers`](https://github.com/ishanjmukherjee/mmss-papers): the MMSS thesis library, behind a Northwestern login, read by `backend/pipeline/parse_mmss_theses.py` from a checkout at `mmss-papers-wt/mmss-papers` beside `grantsearch-wt`.
- [`expo2020-videos`](https://github.com/ishanjmukherjee/expo2020-videos): the Expo 2020 presentations' YouTube videos, posted unlisted by the students.
- [`expo2022-videos`](https://github.com/ishanjmukherjee/expo2022-videos): the voiceovers of the 2022 Expo's ForagerOne posters, also unlisted, downloaded by `backend/pipeline/fetch_forager_videos.py` into a checkout at `expo2022-videos-wt/expo2022-videos`.

## Deployment

Railway builds the `Dockerfile` and deploys the `web` service at prowl.nu on every push to `main`. The service's health check path is `/api/health`, set in the Railway service settings rather than a `railway.json`, so Railway keeps traffic on the old container until the new one has loaded the index and answers; without it, each deploy served 502s for the 10 to 25 seconds the server takes to start.

www.prowl.nu and web-production-b5a13.up.railway.app redirect permanently to the same path and query on prowl.nu (`REDIRECTED_HOSTS` in `backend/app.py`), so search engines find one copy of the site and shared links carry prowl.nu.

prowl.nu is proxied by Cloudflare, which serves `/assets/` from its cache. Railway bills by the byte for what leaves it, so what Cloudflare caches costs nothing to serve.

## Search engines

The site is drawn by JavaScript, so its pages arrive as an empty shell, which search engines that run no scripts, and any that index before running them, see as blank. Each project's page (`/p/NUMBER`) therefore arrives with the project written out in plain HTML (`backend/prerender.py`): its title, disciplines, each record with its people, abstract and links, a faculty project's fellows year by year, and its five similar projects. It says only what the result on the site says, from `search.public`. The app replaces it when it runs, and a browser running scripts hides it until then, so visitors never see it.

- Every project's page names its own address as canonical, since a poster's listings each have a number that leads to the project.
- `/sitemap.xml` lists the home page, each project's page once and the browse pages, 7,606 addresses, and `robots.txt` names it. It is written when the server starts, so it changes with the index.
- `/browse` lists the years from 1980 to 2026, and `/browse/YEAR` lists every project with a record from that year, by kind of record and then by title, each linking to its page (`prerender.browse`). They are plain HTML, with no app, so a crawler that never reads the sitemap still reaches every project by links from the home page: the home page's note for readers that run no scripts links `/browse`, and each project's page links the years it is listed under. Visitors see no link to them, and are not meant to: they are for crawlers. The server writes them when it starts, beside the sitemap.

## Query log

The site logs every search with the results it returned, every project page loaded, and each click, opened abstract and share of a result, to one Postgres table (`events`, in the Railway project's Postgres service). `backend/querylog.py` describes each field and writes the rows; the frontend sends the reports and the headers that tie a tab's requests together (`report` and `visitHeaders` in `frontend/src/App.tsx`).

- A visit is one browser tab: a random id in the tab's `sessionStorage`, gone when it closes. No IP address, cookie or User-Agent is stored. Railway keeps its own request logs, which do hold addresses and URLs, for as long as its plan retains them.
- Rows are kept, with one exception. On 2026-12-18 every visit whose only event was one search made as the page opened was deleted, 2,629,899 rows: from mid-November a crawler that ignores `robots.txt` loaded about 80,000 such searches a day, which made up nearly all of the table's 2.5 GB and of what analytics counted. A visitor who opened a search's link and did nothing else looks the same and was deleted with them, so such visits cannot be counted before that date.
- Queries often name people, so the log stays in the database: don't commit an export. A query that goes into `data/eval/` should be read first.
- Results update as a visitor types, so most logged searches are of a query half typed; the last before a pause, a click or the visit's end is the one they settled on. `shown` says which results were really on screen.
- Open `/?internal=1` once in each browser you build or test the site in (`/?internal=0` undoes it), and its events are marked `internal`. Requests from scripts have no visit id.
- The app logs only when `DATABASE_URL` is set, which on Railway refers to the Postgres service's. The database has no public address, so it is read from inside the project.
- A search whose User-Agent is empty or names a bot, crawler, link preview or script (`BOT` in `backend/querylog.py`) is not logged. A crawler that calls itself a browser is logged like a visitor (see Crawlers and agents).
- To read the log, from a checkout linked to the Railway project: `railway ssh --service web python -m querylog export --days 7` prints it as JSON lines, and `railway connect Postgres` opens `psql` on it. Both go over SSH, so the machine's key must be registered with Railway first (`railway ssh keys add`).

## Crawlers and agents

`frontend/public/robots.txt` asks crawlers to keep to the home page, the project pages and the browse pages, and says in a Cloudflare content signal (`Content-Signal: search=yes, ai-input=yes, ai-train=yes`) that the site may be indexed, used to answer questions and used to train models. It leaves `/api/` open, so that an agent someone points at the site can search for them, and `frontend/public/llms.txt` tells such an agent how.

- Every page links llms.txt in its head, names it in a `llms` meta tag, which tools that fetch pages for a model often pass on, and points to it in text that only a reader running no scripts sees (a project's page points to the project's JSON too), every 404 points to it, and `/.well-known/llms.txt` serves it as well.
- A request that asks for Markdown before HTML (`Accept: text/markdown`), as an agent's fetch can, gets llms.txt from `/` in place of the page, and from a project's page the project written out as Markdown (`prerender.project_markdown`).
- llms.txt lists the API's parameters and the discipline ids by hand, so change it with them.
- Each of them says who built the site, as the footer does for visitors: llms.txt, the note for readers that run no scripts, a project's Markdown, and every page's head, as an `author` meta tag, a `rel="author"` link and schema.org `WebSite` data naming its `creator` (`frontend/index.html`).
- Crawlers that run the page's scripts had been loading every filter and page of the search, about 260,000 loads a day, each one logged. From mid-November 2026 another, which calls itself Chrome 145 on Windows and ignores robots.txt, opened about 80,000 searches a day from some 850 addresses. It was most of Railway's network bill, and nearly all of the query log until its rows were deleted. When the bill or the log grows, group `railway logs --service web --http --json` by `clientUa` and `txBytes` to see who is fetching what.

## Feedback

Every page has a Feedback button beside the wordmark, which opens a short form: whether the visitor found what they were looking for, a text box whose question follows from that answer, which of a few roles describes them, and an email address if they want a reply. Every answer is optional. Responses go to one Postgres table (`feedback`, in the database the query log uses). `backend/feedback.py` describes each column, checks what arrives and writes the rows; `Feedback` in `frontend/src/App.tsx` is the form.

- Each row carries the visit id and `internal` mark of the query log, and the page, search and `seq` the visitor was on, so a response can be read beside that tab's searches. No IP address, cookie or User-Agent is stored.
- Unlike the query log, a response is written before its request is answered, and the form tells the visitor if it could not be sent. Without `DATABASE_URL` nothing can be stored, so in development every Send fails unless it is set.
- A response may hold an email address and whatever its writer chose to say, so the table is private, as the query log is: don't commit an export.
- To read the responses, from a checkout linked to the Railway project: `railway ssh --service web python -m feedback export` prints them as JSON lines, with `--days N` for the last N days. `railway ssh --service web python -m feedback delete ID` removes the rows with those ids, as the export prints them.
- `prowl.nu/feedback` shows the responses in a browser, newest first, each whole however many parts it came in, and reads them again every 10 seconds, so one appears and fills in as it is given. It asks for a password, which is the web service's `FEEDBACK_KEY` variable on Railway (any username); where the variable is not set the page does not exist. It shows the newest 500, and leaves out the site's own testing unless asked. `backend/feedback.html` is the page.
- `prowl.nu/analytics`, under the same password, counts how the site is used from the query log and these responses: visits, the searches people settled on and whether they led to a click or found nothing, what was opened, what became of the feedback question, and the latest visits one by one. `backend/analytics.py` says what each number counts and reads the log; `backend/analytics.html` is the page; `backend/test_analytics.py` checks the counting. It counts only visits that did something, since nearly every visit that only opens a page is a crawler's.
- The endpoint is open, so it keeps only the fields the form sends, each checked, stores at most 3,000 parts a minute and 100 MB of them a day over all visitors, and drops a part that fills the form's hidden field, which only a script would.
- `backend/test_feedback.py` checks all of this (`uv run --with pytest pytest test_feedback.py` in `backend/`); the checks of what is stored need a throwaway Postgres, which the file says how to start.

## More

Read the file for what you are changing:

- `docs/sources.md`: each indexed source, where it is saved, and how it is parsed, linked and carded.
- `docs/search.md`: how search reads a query (quoted phrases, acronyms, names, completion), how projects are filed under disciplines, and the filters.
- `docs/frontend.md`: how results, the discipline chips, links, the feedback form, link previews and the wordmark look and behave.
- `docs/leads.md`: sources not yet indexed, and where to look for what the indexed ones lack.
- `ROADMAP.md`: what is planned.
