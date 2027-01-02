# Prowl

Northwestern undergraduate research, 1980 to 2026, searchable at prowl.nu. `README.md` says what it indexes, how search works and how to run it.

## Writing docs

Write here and in `docs/` only what the code, `git log` and a search of the repository don't tell you: settings that live outside the repository, the history of the data, privacy rules, what must be kept in step by hand, approaches tried and dropped, and sources that were looked for and are not there. Say what the code does in its docstrings, and why a change was made in its commit message. Leave out counts that change with the index.

## Presenting mockups

Show the user mockups as screenshots, with the options side by side, not as Claude Artifacts.

## Fixing what search gets wrong

Don't trust your own rules.

- Find why a case fails and fix that, not the case. "norse" was read as "noise" because the dictionary lacked it: the fix was a better dictionary, where a minimum word length only hid the gap and stopped "balck" from being corrected.
- Don't write a rule from the example in front of you. Favoring swapped letters was proposed only so that "fmir" would be read as "fmri" and not as "fair", and over thousands of real misspellings it did no better.
- Before writing a rule, a threshold or a word list, look for a published list or an established method, and use it whole. If a rule was written to fix one example, or a list keeps needing entries added by hand, stop and find the general cause.
- Where no such source exists, say that the list or number is ours, and have it attacked by agents who didn't write it before relying on it.

## Raw data

The pipeline reads only what is saved under `data/raw/<source>/`, never the sites it came from: live pages, Wayback Machine captures and Common Crawl records all disappear. The scripts that download (`backend/pipeline/fetch_*.py`, `scrape_*.py`) skip every file already saved and pin the captures they use, so rerunning one without `--refresh` makes no request.

Each source's parser writes `data/records/<source>.jsonl`, all in the shape `backend/pipeline/records.py` describes, and every later stage reads only those files.

Git LFS holds `data/raw/` and `data/pdfs/`, and clones skip both (`.lfsconfig`). Fetch a source with `git lfs pull -I "data/raw/<source>/**" -X ""`, and the hosted PDFs, which `upload_files.py` needs, with `git lfs pull -I "data/pdfs/**" -X ""`.

LFS storage is short: GitHub includes 10 GiB across all the account's repositories, counts every version of a file ever pushed, and refuses pushes past that. Rewriting history frees nothing; only GitHub's support, or deleting the repository, does. So what is rewritten often doesn't belong in it. The search index was in it until 31 December 2026, a full copy for each version, and is now on R2 (`backend/index_file.py`); commits from before then need the LFS version, and GitHub may have purged it. Nothing deletes old versions from R2, whose free 10 GB holds about 30 of them beside the hosted PDFs.

What isn't public stays in private repositories, also in Git LFS:

- [`mmss-papers`](https://github.com/ishanjmukherjee/mmss-papers): the MMSS thesis library, behind a Northwestern login, read from a checkout at `mmss-papers-wt/mmss-papers` beside `grantsearch-wt`. The papers alone, under the library's file names, are also in a private [Google Drive folder](https://drive.google.com/drive/folders/1hht11rS5st79RnCk4rVPMU1Ko9oPea_7), "Prowl: MMSS theses (mmss-papers)", and in the R2 bucket `prowl-private`, named by library item id, which has no public address and must not be given one.
- [`expo2020-videos`](https://github.com/ishanjmukherjee/expo2020-videos): the 2020 Expo presentations' YouTube videos, which the students posted unlisted.
- The 2022 Expo's videos, unlisted too, are stored in a private [Google Drive folder](https://drive.google.com/drive/folders/1OsRlgX1JWWv1LjOh459m3xWwpM3tUMNo) and not in Git, for want of LFS storage: `expo2022-videos` on GitHub is empty. The folder is a copy of the checkout `fetch_forager_videos.py` downloads into, `~/expo2022-videos-wt/expo2022-videos` on `fire-lightrail`, where `rclone` is signed in to the Drive as `gdrive`. To fetch them, or with the two paths swapped to send new ones: `rclone copy gdrive: <checkout> --drive-root-folder-id 1OsRlgX1JWWv1LjOh459m3xWwpM3tUMNo`, and `--exclude '/.git/**'` when sending. That sign-in can change anything in the Drive, so name the folder in every command. It uses rclone's shared Google client, which is to be heavily rate limited from 1 April 2027; after that it needs a client ID of its own.

## The API's shape

Nobody outside this repository is known to use the API. Until someone clearly does, change it liberally, both what agents use and what the site uses, and prefer simple code to backward compatibility.

There are two searches, which find the same projects. `/api/search` is for agents: few parameters and short, flat results (`backend/brief.py`). `/api/site/search` is the site's own, with all its controls need, and is left out of `llms.txt` and `/openapi.json`.

What both take is one class, `SearchParams` in `backend/app.py`. Add a parameter there and use it in `find`, not in either endpoint, and the two can't drift apart. Agents may send `all` and `verbatim` too, but `llms.txt` leaves them out: quotes already keep an agent's words as typed. In January 2027 one endpoint for both, with a `full=1` for what the site needs, was tried and dropped: one address then answered in two shapes, its parameters had to be hidden from agents one by one, and Railway's HTTP log could no longer tell agents from the site.

`backend/responses.py` describes what `/api/site/search` and `/api/project` return, and the frontend's types are generated from it. After changing it, or what `search.public` gives, run `uv run python -m responses` in `backend/`, then `npm run types` in `frontend/`. `backend/test_responses.py` and `frontend/src/api/types.test.ts` fail until both are done.

## Deployment

Railway deploys the `Dockerfile` as the `web` service on a push to `main`, unless the push changes only root Markdown files, `docs/`, `prompts/`, `data/raw/`, `data/eval/`, evals or tests. That list is the service's watch paths, set in Railway: if the server comes to read any of these, take it off the list. The health check path, `/api/health`, is set in the Railway service settings, not in the repository; it keeps traffic on the old container until the new one has loaded the index, where without it each deploy served 502s for 10 to 25 seconds.

The web service's `VOYAGE_API_KEY` has queries embedded with the index's model; without it the site still works, on the smaller model it otherwise falls back on (`docs/search.md`, "The query model"). The queries go to Voyage, so a key from another account needs that account opted out of Voyage's storing and training on what it is sent, as this one is.

Voyage is paid from a balance that doesn't recharge itself, and it has no address to ask the balance of. `.github/workflows/voyage.yml` therefore asks the site every six hours whether Voyage still answers, and GitHub emails the owner when it doesn't. GitHub stops scheduled workflows in a public repository after 60 days without a commit; turn it on again under Actions.

After a push to `main`, run `python3 backend/deployed.py` to wait until the site serves it. It ends within seconds of that, or within half a minute of the deploy failing.

Cloudflare proxies prowl.nu. Railway bills by the byte served, and Cloudflare serves `/assets/` from its cache for nothing. It caches `robots.txt` too, so a change to it reaches crawlers only once its cached copy expires, unless it is purged.

Three of Cloudflare's defenses against bots were turned off on 1 January 2027, for refusing agents the site wants. Leave them off:

- Bot Fight Mode challenges requests from data centers, which agents and the Voyage check come from, and no rule can exempt them from it. In its last day it stopped some 120 requests, nearly all one scraper's for projects' pages, and not the crawlers that make most of the traffic.
- Browser Integrity Check refused Python's `urllib` and Perl's `libwww-perl`, `/llms.txt` included.
- JavaScript detections put a script in every page for Bot Fight Mode to read.

A custom rule there, "Challenge Chrome/145 Windows crawler", was turned off on 2 January 2027, and kept so it can be turned on again. It challenges everyone whose User-Agent is that one version of Chrome, and by then the crawler it was written for had all but gone: it caught 38 requests in a day. Turn it on if that crawler comes back.

## Crawlers and agents

The site is drawn by JavaScript, so the server writes plain HTML for whoever runs no scripts (`backend/prerender.py`): each project's page, and `/browse`, which lists every project by year. Both may say only what the site itself shows, from `search.public`. The year pages are for crawlers that follow links rather than read the sitemap, and are deliberately not linked anywhere a visitor sees. The sitemap and the year pages are written when the server starts.

The site wants to be indexed, quoted by agents and trained on: `robots.txt` says so in a content signal, and leaves `/api/` open so an agent can search for whoever sent it. `frontend/public/llms.txt` tells it how.

The sitemap was submitted to Google Search Console and Bing Webmaster Tools on 1 January 2027. Two records in prowl.nu's DNS keep the site verified there, so leave them: the `google-site-verification` TXT record, and the CNAME to `verify.bing.com`.

`llms.txt` leaves things out on purpose: don't add to it to make it complete. Some agents read only the first several thousand characters of a page, and less capable ones do worse the more there is to read. Until late December 2026 it described everything the API did, in 7,754 characters, and the list of disciplines and the advice at its end were past what such an agent saw. It leaves out `/api/site/search` and what only the site needs (weaker matches, `verbatim`, how a query was read, how many results are filed under every discipline chosen), `/api/project`, since a project's page says the same, and `/browse`. A new feature of the site's search belongs in neither `llms.txt` nor `/api/search` unless an agent can't do its work without it. A filter is the exception: both searches take the same ones, and `llms.txt` lists them. What `llms.txt` does say, the parameters and fields of `/api/search` and the discipline ids, is written by hand, so correct it when they change.

Crawlers that run the page's scripts load every filter and page of the search. In late 2026 they made most of Railway's network bill and nearly all of the query log, chiefly one that calls itself Chrome 145 on Windows and ignores `robots.txt`. When the bill or the log grows, group `railway logs --service web --http --json` by `clientUa` and `txBytes`.

## Query log and feedback

Searches, project pages loaded, and clicks, opened abstracts and shares go to the `events` table, feedback to `feedback`, both in the Railway project's Postgres; `backend/querylog.py` and `backend/feedback.py` describe the columns. Both stay private: queries name people and feedback holds email addresses, so never commit an export, and read a logged query before it goes into `data/eval/`.

There is no query log to trust yet: nearly all its rows are crawlers'. Don't decide anything about search by what it says people type.

- A visit is one browser tab, an id in its `sessionStorage`. No cookie is stored.
- Every event keeps the visitor's IP address, and the `visits` table keeps, once a visit, what its requests say of it: address, User-Agent, where Cloudflare places the address, its network, the browser's own time zone, language, screen and referrer, and its Client Hints (`backend/visitors.py`). Visits before 2026-12-18 have no row and no addresses.
  - The app sees Cloudflare's address, so a Transform Rule on the prowl.nu zone ("Prowl visitor details", under Rules, Transform Rules, Request Header Transform) sets `X-Edge-City`, `X-Edge-Asn`, `X-Edge-Bot` (Cloudflare's `cf.client.bot`) and the like on every request, with `X-Edge-Key`, a secret equal to the web service's `EDGE_KEY` variable; the app believes `CF-Connecting-IP` and the `X-Edge-*` headers only beside it. The key is also kept on the exe.dev VM in `~/.prowl_edge_key`; to change it, change both the rule and the variable, and to add a header, add it to the rule.
  - Network names come from DB-IP's free table (`data/asn_names.tsv.gz`, written by `backend/pipeline/fetch_dbip.py`; run it now and then for new networks). Its license asks for the credit "IP Geolocation by DB-IP", which the analytics page gives.
- On 2026-12-18 every visit whose only event was one search made as the page opened was deleted, 2.6 million rows, nearly all of them one crawler's. A visitor who only opened a search's link was deleted with them, so such visits can't be counted before that date.
- The search or project a page opens on is asked for as its HTML arrives (`frontend/src/early.ts`), so it reaches the log even for a visitor who leaves, or goes back, before anything is drawn. Before late December 2026 it was logged only once the app ran, so don't compare counts of visits that did no more than open a page across that change; an event's `sha` says which side it is on. The analytics page counts no such visit, nor the search gone back from.
- For about five hours on the evening of 2026-12-26 (Chicago time), a visit that opened a page of results with no words searched for, came from no other site and did nothing more was counted in `passed` events, not logged, to keep a crawler's visits off the database's disk. It also left out a few people's visits a day, so it was taken out.
- As the server stops it writes the events still queued, for which the service's `drainingSeconds`, set in Railway, gives it 15 seconds on a deploy. Until 2026-12-27 it had none, and what was queued at a deploy could be lost.
- Results update as a visitor types, so most logged searches are half typed: the last before a pause, a click or the visit's end is the one they meant.
- What a User-Agent that names a bot or script, or is empty, does is logged as device "bot" (`BOT` in `backend/querylog.py`). From 2026-11-30, when such searches came to 260,000 a day, to the end of the year they weren't, so counts of them can't be compared across those dates.
  - At the end of December 2026, by samples of Railway's HTTP log over three days, they were some 15,000 a day, nearly all from Meta's `meta-externalagent`, which loads the search's addresses though `robots.txt` asks crawlers not to and calls `/api/search` as often, always for a list and never with words.
- One crawler that calls itself a browser makes nearly all the rows, some 75,000 pages a day: nearly every combination of filters once, almost never a project's page, through 21 hosting networks and tens of thousands of addresses. It began before 2026-12-18 and is told by its window, 1919x992, together with a User-Agent of Chrome on Linux (`X11; Linux x86_64`, version 159 in December 2026): no one else had both in 630,000 visits. If it changes, group the `visits` table by `user_agent` and `view`.
  - From 2026-12-27 until this was undone at the turn of the year, the pages it opened were only counted, in the `pages` of the `crawled` events, and a project's page a bot loaded was not logged. So what crawlers search for is unknown for those days, and counts of `search`, `project` and `visits` rows can't be compared across them. It was undone because what crawlers search for turned out to matter, for what embedding their queries costs (`docs/search.md`, "The query model").
  - Its pages take some 110 MB a day of the database's disk, so a week on they are compressed into the `archive` table, at about a tenth of that (`backend/archive.py`): some 4 GB a year, on a 5 GB volume of which 1.2 were used on 31 December 2026. `railway volume list` says how much is used. When it nears full, copy the oldest days' `body` to the R2 bucket `prowl-private` and delete those rows. R2 wasn't used from the start because the move would no longer be one transaction and the server would need a key to the bucket.
- Open `/?internal=1` once in each browser you build or test in (`/?internal=0` undoes it), and its events are marked `internal`.
- Nothing is logged or stored without `DATABASE_URL`, so in development every feedback Send fails unless it is set. The database has no public address.
- From a checkout linked to the Railway project, once `railway ssh keys add` has registered the machine: `railway ssh --service web python -m querylog export --days 7`, `python -m querylog visits --days 7` for the visits table, `python -m feedback export [--days N]` and `python -m feedback delete ID` the same way, and `railway connect Postgres` for `psql`.
- `prowl.nu/feedback` shows the responses as they come in and `prowl.nu/analytics` counts how the site is used. Both ask for the web service's `FEEDBACK_KEY` as the password, and don't exist where it is unset.
- `backend/test_feedback.py`, `test_analytics.py`, `test_querylog.py` and `test_visitors.py` skip their database checks without `TEST_DATABASE_URL`, a throwaway Postgres that `test_feedback.py` says how to start.

## Agents and provenance

Readings that need judgment (whether two records are one project, a project's card, its disciplines, an acronym's expansion) are written by agents under the briefs in `prompts/`, and merged by the scripts that batch them.

- `backend/pipeline/agy.py` runs a brief over batches with headless Antigravity CLI agents. It runs on the exe.dev VM `fire-lightrail`, which is signed in to agy; agy there reads its saved sign-in only inside an SSH session, so a shell from exe.dev's exec is refused as signed out unless `SSH_CONNECTION` is set, which the script does.
- `backend/pipeline/claude_code.py` calls headless Claude Code, which is signed in on the same VM to a Claude subscription, and returns what an agy call does, so its runs go in the same ledger. The ranking eval's screen and first judge use it (`docs/eval.md`).
- Gemini 4 Neon at medium effort is the default. Medium and high were compared on the AY URG links and cards in December 2026: they agreed on nearly every link verdict, every link high made medium made too, and medium's cards were as good and tighter, in about half the time.
- Before a brief is run over everything, run it on a handpicked batch and read what comes back; fix the brief where the answers expose a real flaw.
- `data/provenance.jsonl` records who wrote what from the AY URG work on: every agent call, which run's answers were kept when two read the same ids, and what was set by hand. Readings made before it began are not in it.
- `uv run python -m pipeline.agy report` sums tokens and list-price dollars, and estimates what agy's and Claude Code's limits hold from the quota readings taken around each run. Over the AY URG work, at third-party list prices for Neon ($3 and $15 a million tokens in and out), that was about $32 a five-hour window and $110 to $130 a week. The readings are whole percents, and any other use of the account at the time counts as the runs'.

## Shared machines

- `fire-lightrail` is signed in to Railway as well, with `~/grantsearch-wt/grantsearch` linked to the project: read `railway metrics` and `railway logs --build` there before guessing at what production does, and leave the sign-in on the VM.
- Remove a linked worktree once its branch has merged (`git worktree remove`). Each holds its own index and virtualenv, 2 to 3 GB, and merged ones were part of what has filled `fire-lightrail`'s disk.

## More

- `docs/sources.md`: what each source holds, what was looked for and isn't there, and the judgments made in reading it.
- `docs/search.md`: the decisions behind query reading, fusion, the query model, where results end, names, acronyms, disciplines and filters.
- `docs/eval.md`: the decisions behind how ranking is measured and tuned, and what the measure has not been checked against.
- `docs/frontend.md`: the decisions behind how results and controls look and behave.
- `docs/leads.md`: sources not yet indexed, and where to look for what the indexed ones lack.
- `ROADMAP.md`: what is planned.
