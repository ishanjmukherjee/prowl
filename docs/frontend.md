# Frontend

The decisions behind how results and the controls around them look and behave. `frontend/src/` says how.

## Nothing moves under the reader

Results update as a visitor types, so whatever is on screen must stay put: on a phone the filters over the results keep to one line whatever is chosen, new results don't scroll the page while one of their menus is open, and the feedback question goes in below what is in view.

## The filters beside the results

Over the results, the intro, the search box and three rows of filters filled the top half of a laptop's window before the first title. Where the window is wide enough the filters are now beside the results, and stay in view as those scroll; elsewhere they are still over them.

- The results are 580px wide, for lines of some 75 characters. At the 648px they had been, a line ran to 85 on average.
- The counts beside the filters are of what choosing each alone would leave. With a field chosen the others therefore keep their counts and their order, though choosing a second one adds to the results rather than narrowing them.
- The fields are in the order of their counts, so they do change places as a query is typed. They are under everything else in the column, so nothing but themselves moves.
- The years aren't set to those of the results: they say what the visitor chose, and a bound that came by itself would read as a filter they never set.
- One line says what the site is. In a line of its own across both columns it belonged to neither and looked stray, so it is over the filters, under the wordmark. It is "Search Northwestern undergraduate research" since the years are in the filters, and "Northwestern undergraduate research since 1980" read as a title with nothing under it.

## The filters over the results

On a phone the filters took three lines, and the first result began halfway down the screen. They are now one line, two menus and the types as chips (`frontend/src/search/Filters.tsx`), and the line on what the site is has gone into the count of projects.

- A single button beside the search box took no line at all, and was dropped. It can't say what there is to filter by, and the search itself can't stand in for two of the filters: "sleep theses" and "sleep 2023" find mostly other types and years. It does find a field that is typed.
- "Type" over a closed menu says nothing, and no other word did better ("Source", "Program"). As chips the types need no name. They have shorter ones there than beside the results, and another order, so that the first in view aren't all grants.
- The types chosen come first, though chips then move as they are tapped: with years and a field chosen there is room for one type, and it should be one that is on.
- Of several fields the menu names the first and counts the rest in smaller type. At the name's own size "+1" read as part of it; "2 fields" is shorter but names none.
- The count says what the site is while nothing is searched for: "7,821 Northwestern undergraduate research projects". As a line over the search box it took its room from every search, and hiding it once words were typed moved the box as they were. On the narrowest phones the count takes two lines, which was preferred to leaving out "research".

## What a program is

The intro used to link SURG, Expo, NURJ and Leopold, and visitors had not all heard of them. Each is now described over the results when they are filtered to it alone (`frontend/src/search/Program.tsx`).

- The descriptions are ours. The programs' own sentences, tried first, are written for applicants: they give amounts that go stale, run long on a phone and don't always name the program.
- They are written to fit three lines on a phone. The program's name is the link, where "About SURG" after the sentence repeated it.
- Most indexed theses are from MMSS, which requires one of everyone, so the description says "often", not "always", for honors. No page explains theses for the whole University; the link is to Weinberg's on honors in a major, whose departments nearly all of them are from.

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

## An answer's first results

A page of thirty results is drawn in two steps, its first few and then the rest (`first` in `frontend/src/search/useSearch.ts`), since the browser shows nothing until a step is done, and a slow phone needs a third of a second for all of them.

- The rest are drawn as a React transition, which gives way to a key pressed meanwhile. Drawn in one go after the first few, they came a little sooner but kept the page busy for about twice as long at a stretch.
- Results that the last answer had too stay on the page through both steps, though drawing them again with the first few puts those off a little. Taken away and drawn anew, an abstract that was open would close, and the keyboard's place in the page be lost.

## When no answer comes

A search or a project's page that gets no answer is asked for again by the page itself, for about a minute, and then whenever the browser comes back online or the visitor asks (`frontend/src/api/request.ts`). It says so in the place of the count, which is the last search's, on the count's own line: the notice comes and goes by itself, so it must not move the results under it.

- An answer that is slow to begin can't be told from one that will never come. The page gives up on a try after 15 seconds without a byte, so where the server needs 20 seconds the results come after 36. That was taken as the lesser harm: a phone that changes networks is left with a connection nothing comes back on, and in Chromium a page that only waited still had no results after nearly two minutes.
- Coming back online is taken from the browser, but not being offline: a request that can go nowhere costs no one anything, and browsers can be wrong about it.

## Back and Forward

Going Back to a search shows what was on screen when the visitor left it, at once and where they were in it, as a browser does with a page it has kept (`frontend/src/kept.ts`).

- The search is still sent, though its answer is nearly always the one on screen already: that request is how the query log knows of the return.
- Nothing is said when that answer is late or lost, since nothing on screen waits for it.
- The page goes back to the result the visitor was at, not to a distance down the page: the feedback question may have been put or closed above it since.

## Opening a project in place

A result's title opens its project's page without loading one (`open` in `frontend/src/App.tsx`): what the search answered holds all that the page shows of the project, and only the similar projects are waited for. The title is still a link to the page, for a new tab, for copying and for whoever runs no scripts.

- The query log is sent what it was when each page was loaded and the browser kept those left in memory, so that days before and after can be compared: the project is asked for once, Back asks for nothing, and a search made on the project's page isn't said to follow any results. One thing differs: after a reload nothing is kept, so Back asks the server for the list, and the log has a `load` more. A browser that loads a page again on Back takes the page and its answer from its own copy, and the server sees neither.
- Back to the results draws them again, which took 0.1 s longer than showing a page the browser had kept in memory, with the CPU slowed four times. No single step stands out: a quarter is React making thirty results, and most of the rest the browser styling, laying out and painting them. Keeping the search page in the document, hidden, would save React's part, but everything that counts or measures what is on the page would then have to leave it out.
- What Back loses that a page kept in memory had: selected text, and a filter's menu if it was open, which a click on a title closes anyway.
- In Firefox, going two entries back at once from another page to one it kept in memory shows the entry that page was left on, not the one gone to. It did so between two pages of results before, and now does between a project and its results. One entry at a time is right. The Navigation API tells which entry it should be, but WebKitGTK's named a wrong one after an entry was added, so it isn't relied on.
- A tab would stay on the app it was opened with for as long as it is open, since no page is loaded after a deploy. So the server names its app with each answer (`X-App`), and once that isn't the tab's, a title is left to be the link it is, which loads the page and the new app with it. The page never loads itself again, which could go on without end while a deploy has two servers answering.
- Loaded pages had a fault that these don't: Firefox gives a page it kept in memory the tab's `sessionStorage` as it was when the page was left, so searches made after Back took numbers already used in the visit.

## The next page

The next page of results is asked for as the visitor nears the end of the one before, and shown when they press for it (`frontend/src/search/ahead.ts`).

- Scrolling down to within a screen of the pager is the sign. A page that is only loaded asks for nothing more: crawlers that run the page's scripts are most of the traffic, and some have a window as tall as the page, so the pager's being in view says nothing. A pointer on a link isn't a sign of its own, since no one can point at the pager before scrolling to it.
- Only the next page is asked for, not the others the pager links.
- The search is still sent on the press, as on Back, so that the query log tells what visitors asked for. A next page that is pressed for is therefore sent twice, and one that isn't is sent once for nothing.

## A word read as another

When the search matches a word other than the one typed (`docs/search.md`), the page says so as Google does, which visitors already know: "62 results for sleep and *memory*", the whole query with the word matched slanted and heavier, and under it "Search instead for sleep and memroy". After that link is taken it is "62 results. Did you mean sleep and *memory*?".

- Two shorter forms were tried and dropped. One explained itself ("No project uses “memroy”, so “memory” was matched instead") and was too long to take in at a glance. One named only the words that changed ("62 results for memory"), which read as a search for that word alone and gave the eye nothing to compare.
- The results are those of the query it names, so the count beside it is true of it. The query is a link that puts it in the box in the visitor's place, as Google's does.
- "Search instead for" searches again with `verbatim=1` in the address, as Google's link adds `nfpr=1`, and lasts until the query is edited. No project uses the word, so it cannot find the word itself: it gives the search of the query as typed, and for a name the results without the person it was taken for.
- A word the search only finished ("evanst" as "evanston") is not named, though it is searched as finished. Results come as a visitor types, so nearly every search passes through unfinished words, and finishing one is what they expect.
- The page loads no italic of its face, so the slant is the browser's own, as an untitled project's title is.

## Disciplines

- The disciplines on a result are plain grey words, not tags. A tag is what a source says of the project; the disciplines are Prowl's own filing, the one thing on a result that no source prints.
- `frontend/src/disciplines.json` is a copy of the backend's list, which `pipeline.disciplines` refuses to run without, and an area's name in a link (`discipline=social-sciences`) is spelled by one rule in both `pipeline.disciplines` and the frontend. Change them together.

## Weaker matches

A query's results stop where its relevant projects do (`docs/search.md`), so a visitor who wants more must be able to get them: the weaker matches are offered after the last result, and in place of "No projects match" when nothing matches well. Showing them leaves the visitor where they were, scrolled as far down as they were, so that the weaker matches appear where the button was. Where the results exactly fill their last page nothing would appear there, so the next page opens instead, from its top. A new query leaves them out again.

They follow the results as a part of their own, under a "Weaker matches" heading like the parts of a search over several disciplines, and are not mixed in where the ranking puts them: mixed in, the visitor could not tell which results the search stands behind. The count over the results is of those alone, so "16 results" means what the search found; with the weaker matches shown it names both and offers to leave them out. The pages then run on through the weaker matches. Nearly every project is a weaker match of any query, so a pager of a few pages grows to hundreds, and it too shows where the results end: the pages of weaker matches alone are grey, after a rule. A page that holds both counts as one of the results', and its heading says where they end on it. However far on the visitor is, the last page with results stays among the numbers, as the way back.

## Order of results

A query's results can be put newest first, by a switch beside their count; best match stays the default. Sorting by date is worth having only because results now end where the relevant projects do: over the whole ranking it would open on this year's least relevant projects. The weaker matches, when shown, are sorted after the results rather than among them, for the same reason they follow them at all. The order lasts over new queries, as the filters do, while showing the weaker matches does not: it answers one query. The switch is not shown when browsing, which is newest first already.

## Projects with several stages

A project linked across sources (a SURG grant, then an Expo poster, then a NURJ paper) is one result, and it must read as one piece of work at several stages: shown as a grant's title over an Expo heading with another title, a visitor took it for two projects stacked.

- The title is the one the work was last known by, from its latest poster, thesis or paper (`projects.last_title`). A grant's title is a proposal written before the work, and the 2014 and 2018-22 SURG lists cut it at 40 characters ("FabV Role: TCS Tolerance in Pseudomonas"); it heads only a project of grants. Leopold projects already took their latest year's title, for the same reason.
- The tags are in the order the project went through its stages, with an arrow between them. Within a year a poster (spring) comes before a thesis, a paper and a SURG grant (summer), and an academic-year grant (fall) last, so a grant can come after a poster. A SURG grant is placed by the summer it funds, not by its award: the winners are announced in April (2014's on April 21), and Expo and the Symposium are held from mid-May to June 2, before the summer's work. Posters from a grant's own year describe work still planned (Expo 2021's credits its SURG grant and says "I plan to conduct semi-structured interviews"), while those of the next year speak of "last summer".
- Each stage is a section, newest first, headed by what it was ("Presented at Expo 2023", "Published in NURJ 2016", "Funded by SURG 2022"), with its own title only where it differs from the card's, as the work was known then ("Funded by SURG 2022, as “Young Supernovae Sample from ZTF”"). Newest first, the abstract under the heading is the one the title belongs to, and the grant, which has no abstract, is one line at the end. Oldest first put a second title straight under the first, which is what confused.
- An abstract is shown once, under the newest stage that gives it.
- People are named once too. The byline gives the students and the advisors every stage agrees on, and a stage says only what it adds: "Also advised by Valentino Tosatti", "With Joshua Chi". Until January 2027 an advisor who was at one stage only took every advisor out of the byline, and each stage then named everyone again.
  - Where the stages have no advisor in common the byline gives none and each stage gives its own, as with a grant under one professor and a poster under another. Giving the latest one's in the byline would have made them the whole project's.
- Leading with the record of the most complete kind (a paper over a thesis over a poster) was considered and dropped: most linked theses and a quarter of linked NURJ papers have no abstract, so the card would open on a bare link above the poster that says what was done.

## Faculty projects

"Faculty project of Michelle Molina, with students" has to say that the names after it are students. "Assisted by Leopold Fellows", which it replaced, was longer and left that to be worked out.

This line and the students of each year are the project's byline, as far under the title as any other result's. With the students set apart below the line, its colon pointed at nothing; with everything in a byline's grey, no name stood out in a list of several years, so the students are in an abstract's color. The professor's name is not: bright too, or bright in every result's byline, names made the list too busy. The line and each year are 4px apart, more than the lines one wraps to: at one spacing throughout the years ran together with the line and each other, and with a wider gap under the line alone it came away from its list.

## Links on results

A link to a record's own document names its source and year ("NURJ 2015 post", "Thesis 2015") unless a section heading above it already does: "Paper" or "Post" alone didn't say what it led to. A link to a page listing many records always names the page ("SURG 2015 winners").

## Feedback

The question is put once, among the results, after the visitor has had something to judge: on coming back from a link out of a result, or after a query's results have been on screen for 20 seconds. Never on arrival or while typing. A browser that answered isn't asked again, and one that saw the question isn't asked for 12 weeks. Its answers are counted against the query log's `ask` and `dismiss` events.

The button is out of the way on purpose: in the highlighter green it had, it was the loudest thing on a phone. It floats in the window's corner only where it covers no results.

On a phone the form opens in the page, since over the page it would hide the results it is about.

## Link previews and the wordmark

The server draws the link preview (`/card.png`, `backend/preview.py`) when it starts, so its count of projects keeps up with the index. `design/icon/draw.py` draws the iPhone icon and `design/wordmark/draw.py` the wordmark. Their docstrings say how to run them and what was decided by eye. Apple keeps a link's preview once fetched, so test a change with a link it hasn't seen (`prowl.nu/?v=2`). Judge the wordmark in the header at its real size, 40px tall on a desktop and 30px on a phone, not enlarged. Beside the search box it is 34px.

## Footer

"Built by Ishan Mukherjee" sits under a rule across the column, and its link to ishanjmukherjee.github.io opens in a new tab, so a visitor keeps their search. Flush left without the rule, it read as a stray caption.
