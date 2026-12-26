# Frontend

The decisions behind how results and the controls around them look and behave. `frontend/src/` says how.

## Nothing moves under the reader

Results update as a visitor types, so whatever is on screen must stay put: the discipline row keeps one line and its height whatever is chosen or offered, the list of all disciplines doesn't scroll the page while it is open, and the feedback question goes in below what is in view.

## The first request

The HTML itself sends the page's first request (`frontend/src/early.ts`), so that the answer and the app come at once rather than one after the other.

- It is sent at a low priority. The answer is of no use before the app, and at the default one it can take turns with the app on a slow link: on a simulated one that shared itself so, a search page was drawn about 0.1 s later. The names to complete are sent for at a low priority too: at the default one they came before the results whenever the server took long to answer, by 0.7 s.
- It is a script because the request carries the query log's headers, which `<link rel="preload">` can't.
- A project's page is asked for though its HTML holds the answer (below): `/api/project` is what logs that the page was opened.

## A project's page before the app

A project's page arrives drawn, so it can be read at the first paint, and the app takes it over as it stands (`Drawn` in `backend/prerender.py`, `frontend/src/draw.tsx`). It is drawn by the app's own components when the site is built, not by the server in Python: a second account of how a project looks would have to be kept like the first by hand.

- The drawn page comes in a script, beside the plain HTML for readers that run none (`AGENTS.md`), so that they are sent nothing twice.
- The page holds the answer it was drawn from, so it needs nothing more: when no answer comes to the request, it says nothing.
- Without `frontend/drawn.db` the app draws the page itself once it has the answer, as in development. To see the drawn page there, run `uv run python -m prerender` in `backend/`, then `npm run build` and `npm run draw` in `frontend/`, and open the server's own port; run them again after changing how a project or the search page looks.

## The search page before the app

The search page arrives with its frame drawn, everything but what the search answers, and the app takes that over too (`frontend/src/search/frame.ts`). It is drawn when the site is built, like a project's page, and its script puts the address's query in the box, so the HTML is the same for every search. Where there is no query or filter, the frame holds the newest projects as well, which are the same for every visitor until the next deploy.

- An address with a filter is left to the app: the script would need its own account of how each chosen filter looks, and the disciplines' row is laid out by measuring it. A visitor probably comes to such an address from the site itself, with the app already in the browser's cache, where the frame saves little.
- What a visitor types or chooses on the frame is searched once the app has come, after the address's own search, as if they had been quick on a page that was ready.
- Where the app's script can't be had, the frame says so where the count goes, and trying again loads the address of what was typed and chosen. The likeliest cause is a deploy: the page names a script that the server answering no longer has, or doesn't have yet. The server therefore marks a missing file as not to be kept: Cloudflare otherwise tells browsers to keep the 404 for four hours, and in tests Chromium then didn't ask for the script again, even on a reload. Firefox and WebKitGTK did.
- The newest projects are a start on the answer, not in place of it: the search is still sent, since that is what the query log counts, and the log says of a search that its results were on screen only once its answer came.
- Six are drawn, which fill a window 1,400 px high however short they are. With ten, the HTML would be more than the 14 KB or so that a server sends before it hears back from the browser.
- The footer waits for all of the results, which would push it away, and so do the pages' numbers.
- A link on one of the newest projects works before the app has come, but the click isn't logged, as on a project's page.
- It doesn't ask for the font early, as a project's page does: on a slow link that held up the app by about 0.2 s, and the first paint a little.

## An answer's first results

A page of thirty results is drawn in two steps, its first few and then the rest (`first` in `frontend/src/search/useSearch.ts`), since the browser shows nothing until a step is done, and a slow phone needs a third of a second for all of them.

- The rest are drawn as a React transition, which gives way to a key pressed meanwhile. Drawn in one go after the first few, they came a little sooner but kept the page busy for about twice as long at a stretch.
- Results that the last answer had too stay on the page through both steps, though drawing them again with the first few puts those off a little. Taken away and drawn anew, an abstract that was open would close, and the keyboard's place in the page be lost.

## When no answer comes

A search or a project's page that gets no answer is asked for again by the page itself, for about a minute, and then whenever the browser comes back online or the visitor asks (`frontend/src/api/request.ts`). It says so in the place of the count, which is the last search's, on the count's own line: the notice comes and goes by itself, so it must not move the results under it.

- An answer that is slow to begin can't be told from one that will never come. The page gives up on a try after 15 seconds without a byte, so where the server needs 20 seconds the results come after 36. That was taken as the lesser harm: a phone that changes networks is left with a connection nothing comes back on, and in Chromium a page that only waited still had no results after nearly two minutes.
- Coming back online is taken from the browser, but not being offline: a request that can go nowhere costs no one anything, and browsers can be wrong about it.

## A word read as another

When the search matches a word other than the one typed (`docs/search.md`), the page says so as Google does, which visitors already know: "62 results for sleep and *memory*", the whole query with the word matched slanted and heavier, and under it "Search instead for sleep and memroy". After that link is taken it is "62 results. Did you mean sleep and *memory*?".

- Two shorter forms were tried and dropped. One explained itself ("No project uses “memroy”, so “memory” was matched instead") and was too long to take in at a glance. One named only the words that changed ("62 results for memory"), which read as a search for that word alone and gave the eye nothing to compare.
- The results are those of the query it names, so the count beside it is true of it. The query is a link that puts it in the box in the visitor's place, as Google's does.
- "Search instead for" searches again with `verbatim=1` in the address, as Google's link adds `nfpr=1`, and lasts until the query is edited. No project uses the word, so it cannot find the word itself: it gives the search of the query as typed, and for a name the results without the person it was taken for.
- A word the search only finished ("evanst" as "evanston") is not named, though it is searched as finished. Results come as a visitor types, so nearly every search passes through unfinished words, and finishing one is what they expect.
- The page loads no italic of its face, so the slant is the browser's own, as an untitled project's title is.

## Disciplines

- The disciplines on a result are plain grey words, not tags. A tag is what a source says of the project; the disciplines are Prowl's own filing, the one thing on a result that no source prints.
- A count chip for an area less one discipline ("Social sciences, 9 of 10") was considered and left out: it needs a threshold at which chips fold into it, and chips would then change as they are clicked.
- `frontend/src/disciplines.json` is a copy of the backend's list, which `pipeline.disciplines` refuses to run without, and an area's name in a link (`area=social-sciences`) is spelled by one rule in both `pipeline.disciplines` and the frontend. Change them together.

## Weaker matches

A query's results stop where its relevant projects do (`docs/search.md`), so a visitor who wants more must be able to get them: the weaker matches are offered after the last result, and in place of "No projects match" when nothing matches well. Showing them keeps the visitor on the page they were on rather than starting again, and a new query leaves them out again.

They follow the results as a part of their own, under a "Weaker matches" heading like the parts of a search over several disciplines, and are not mixed in where the ranking puts them: mixed in, the visitor could not tell which results the search stands behind. The count over the results is of those alone, so "16 results" means what the search found; with the weaker matches shown it names both and offers to leave them out. The pages then run on through the weaker matches; the heading marks where they begin, but the pager does not.

## Order of results

A query's results can be put newest first, by a switch beside their count; best match stays the default. Sorting by date is worth having only because results now end where the relevant projects do: over the whole ranking it would open on this year's least relevant projects. The weaker matches, when shown, are sorted after the results rather than among them, for the same reason they follow them at all. The order lasts over new queries, as the filters do, while showing the weaker matches does not: it answers one query. The switch is not shown when browsing, which is newest first already, and the discipline chips stay those of the best matches, so they don't move when the order changes.

## Projects with several stages

A project linked across sources (a SURG grant, then an Expo poster, then a NURJ paper) is one result, and it must read as one piece of work at several stages: shown as a grant's title over an Expo heading with another title, a visitor took it for two projects stacked.

- The title is the one the work was last known by, from its latest poster, thesis or paper (`projects.last_title`). A grant's title is a proposal written before the work, and the 2014 and 2018-22 SURG lists cut it at 40 characters ("FabV Role: TCS Tolerance in Pseudomonas"); it heads only a project of grants. Leopold projects already took their latest year's title, for the same reason.
- The tags are in the order the project went through its stages, with an arrow between them. Within a year a poster (spring) comes before a thesis, a paper and a SURG grant (summer), and an academic-year grant (fall) last, so a grant can come after a poster. A SURG grant is placed by the summer it funds, not by its award: the winners are announced in April (2014's on April 21), and Expo and the Symposium are held from mid-May to June 2, before the summer's work. Posters from a grant's own year describe work still planned (Expo 2021's credits its SURG grant and says "I plan to conduct semi-structured interviews"), while those of the next year speak of "last summer".
- Each stage is a section, newest first, headed by what it was ("Presented at Expo 2023", "Published in NURJ 2016", "Funded by SURG 2022"), with its own title only where it differs from the card's, as the work was known then ("Funded by SURG 2022, as “Young Supernovae Sample from ZTF”"). Newest first, the abstract under the heading is the one the title belongs to, and the grant, which has no abstract, is one line at the end. Oldest first put a second title straight under the first, which is what confused.
- An abstract is shown once, under the newest stage that gives it.
- Leading with the record of the most complete kind (a paper over a thesis over a poster) was considered and dropped: most linked theses and a quarter of linked NURJ papers have no abstract, so the card would open on a bare link above the poster that says what was done.

## Links on results

A link to a record's own document names its source and year ("NURJ 2015 post", "Thesis 2015") unless a section heading above it already does: "Paper" or "Post" alone didn't say what it led to. A link to a page listing many records always names the page ("SURG 2015 winners").

## Feedback

The question is put once, among the results, after the visitor has had something to judge: on coming back from a link out of a result, or after a query's results have been on screen for 20 seconds. Never on arrival or while typing. A browser that answered isn't asked again, and one that saw the question isn't asked for 12 weeks. Its answers are counted against the query log's `ask` and `dismiss` events.

On a phone the form opens in the page, since over the page it would hide the results it is about.

## Link previews and the wordmark

The server draws the link preview (`/card.png`, `backend/preview.py`) when it starts, so its count of projects keeps up with the index. `design/icon/draw.py` draws the iPhone icon and `design/wordmark/draw.py` the wordmark. Their docstrings say how to run them and what was decided by eye. Apple keeps a link's preview once fetched, so test a change with a link it hasn't seen (`prowl.nu/?v=2`). Judge the wordmark in the header at its real size, 40px tall on a desktop and 30px on a phone, not enlarged.

## Footer

"Built by Ishan Mukherjee" sits under a rule across the column, and its link to ishanjmukherjee.github.io opens in a new tab, so a visitor keeps their search. Flush left without the rule, it read as a stray caption.
