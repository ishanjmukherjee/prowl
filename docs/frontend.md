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

A project's page arrives drawn, so it can be read at the first paint, and the app takes it over as it stands (`Drawn` in `backend/prerender.py`, `frontend/src/draw.tsx`). It is drawn by the app's own components when the site is built, not by the server in Python: a second account of how a project looks would have to be kept like the first by hand. The search page isn't drawn, since its results are the query's.

- The drawn page comes in a script, beside the plain HTML for readers that run none (`AGENTS.md`), so that they are sent nothing twice.
- The page holds the answer it was drawn from, so it needs nothing more: when no answer comes to the request, it says nothing.
- Without `frontend/drawn.db` the app draws the page itself once it has the answer, as in development. To see the drawn page there, run `uv run python -m prerender` in `backend/`, then `npm run build` and `npm run draw` in `frontend/`, and open the server's own port; run them again after changing how a project looks.

## When no answer comes

A search or a project's page that gets no answer is asked for again by the page itself, for about a minute, and then whenever the browser comes back online or the visitor asks (`frontend/src/api/request.ts`). It says so in the place of the count, which is the last search's, on the count's own line: the notice comes and goes by itself, so it must not move the results under it.

- An answer that is slow to begin can't be told from one that will never come. The page gives up on a try after 15 seconds without a byte, so where the server needs 20 seconds the results come after 36. That was taken as the lesser harm: a phone that changes networks is left with a connection nothing comes back on, and in Chromium a page that only waited still had no results after nearly two minutes.
- Coming back online is taken from the browser, but not being offline: a request that can go nowhere costs no one anything, and browsers can be wrong about it.

## Back and Forward

Going Back to a search shows what was on screen when the visitor left it, at once and where they were in it, as a browser does with a page it has kept (`frontend/src/kept.ts`).

- The search is still sent, though its answer is nearly always the one on screen already: that request is how the query log knows of the return.
- Nothing is said when that answer is late or lost, since nothing on screen waits for it.
- The page goes back to the result the visitor was at, not to a distance down the page: the feedback question may have been put or closed above it since.

## Asking ahead of a press

A press that searches waits a round trip to the server, so its answer is asked for a little before it (`frontend/src/search/ahead.ts`): the next page of results as the visitor nears the end of the one before; a source, a discipline in the row, the other order or the weaker matches as a mouse rests on the control or as it is pressed; and a link in a result or a page number as a mouse presses it.

- The search is still sent on the press, as on Back, so that the query log tells what visitors asked for. One that is pressed for is therefore sent twice, and one that isn't is sent once for nothing.
- Scrolling down to within a screen of the pager is the sign for the next page. A page that is only loaded asks for nothing more: crawlers that run the page's scripts are most of the traffic, and some have a window as tall as the page, so the pager's being in view says nothing. The other pages it links wait for a press.
- A mouse has to rest on a control for 80 ms. Simulated over the layout of four searches, one moving from the search box to a result at an ordinary speed asks for 2 filters on its way with no rest, 0.3 with the 65 ms that instant.page waits, and 0.1 with 80.
- Resting on a name, tag or discipline in a result says nothing. They are a twentieth of the results column, so a mouse that follows the text rests on many, and a name is a query new to the server, which takes it some 30 times as long as a filter. A finger put down on one is mostly there to scroll.
- The list of all disciplines is left out, as a mouse rests on many while the list is read.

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
