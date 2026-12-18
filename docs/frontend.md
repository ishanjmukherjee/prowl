# Frontend

How results and the controls around them look and behave, and why.

## Discipline chips

  - [x] A row of chips under the source and year filters (`Disciplines` in `frontend/src/App.tsx`), each choosing or dropping one discipline, with a More button at its end that opens all 37 by area, where a whole area can be chosen at once.
    - The row is one line of the disciplines the search offers, likeliest first. With a mouse, a chip that does not fit in what is left of the line is left out, and a later, shorter one may take its place. Under a finger the row scrolls sideways instead and holds up to twelve.
    - A search that finds nothing offers nothing, so with nothing chosen the row would be the More button alone. The button then stands at the row's start and reads "Any discipline", as the year selects read "Any year", and the row keeps its height, so the notice below does not move as a query stops matching.
    - With no query no result says which are likely, so the row takes the largest discipline of each area before the second largest of any: Economics, Biology, Chemistry, History, Biomedical engineering, Film & media, then Psychology.
    - Chosen disciplines come first in the row, in the order chosen. The rest of the row does not change when one is chosen, since what a search offers does not.
    - In the list, an area's name is a checkbox for all of its disciplines: ticked when all are chosen, struck through when some are. A click chooses the whole area, or drops it when it is all chosen. Its disciplines can still be chosen and dropped one by one, so "social sciences but not law" is the area less one click.
    - An area is not chosen apart from its disciplines: what is chosen is a set of disciplines, and an area whose disciplines are all in it is one chip in the row, under the area's name in semibold, where its first discipline was chosen. Dropping that chip drops them all. Choosing Biology, Neuroscience, Medicine, Public health and Communication sciences & disorders one by one therefore gives the Life sciences & health chip.
    - The row stays one line whatever is chosen, so the results below it do not move. With a mouse, chosen chips that do not fit are counted in a "+N" chip after those that do, which opens the list, where all that is chosen shows; the row then offers nothing more. An area less one discipline is a chip for each of the others, most of them in the count. A count for such an area ("Social sciences, 9 of 10") was considered and left out: it needs a threshold at which chips fold into it, and chips would then change as they are clicked.
    - The list of all disciplines lies over the top of the results and stays open while disciplines are chosen from it. New results do not scroll the page while it is open, so it stays under the pointer. Opening it scrolls the page only as far as it needs to fit, at most until the row is under the pinned search box.
    - The row scrolls away with the page rather than staying pinned with the search box.
    - The chosen disciplines are in the page's link as `discipline`, once each, and a wholly chosen area as `area` in their place (`area=social-sciences`), which `/api/search` takes as it does `discipline`. An area's name in a link is its name in lower case with hyphens, spelled by the same rule in `pipeline.disciplines` and the frontend. One the frontend does not know is dropped. The frontend's list is `frontend/src/disciplines.json`, a copy of the backend's that `pipeline.disciplines` refuses to run without.
  - [x] A result names the disciplines its project is filed under, after its source tags (`.filed` in `frontend/src/App.tsx`).
    - They are plain grey words, not tags: a tag is what a source says of the project, and the disciplines are Prowl's filing, the one thing on a result that no source prints.
    - Each is a link to the search with that discipline chosen. On the search page a click chooses it in place, as its chip would, and one the results are filtered by is in the accent and drops the filter. On a project's page it opens every project in the discipline.

## Weaker matches

- [x] A query's results stop where its relevant projects do (see "Where results end" in `docs/search.md`). After the last, "That is every project likely to match. Show N weaker matches" shows the query's whole ranking on the same page, as its own history entry, with "Leave them out" under each page of it. When nothing matches well, "No projects match well" offers the weaker matches beside the usual advice. The choice is `all=1` in the page's URL, and a new query starts without it.

## Links on results

- [x] Deep-link Expo results to the abstract's page in the program PDF (`#page=N`). `backend/pipeline/parse_expo.py` records the page each entry starts on, and the link reads "Expo 2024 listing (PDF)", or "Listing (PDF)" where the card leaves out the source and year (see below).
- [x] Link each source under its own part of a result, where a result has several.
  - A result with several sections (posters, a thesis, a NURJ paper) used to end in one row of links to all of them. Each section now ends with its own links, which leave out the source and year its heading gives ("Listing", "Paper", "Post"), and a grant's link to its winners page sits under the result's byline, since the title and byline are the grant's. When this was built, at most 255 of the 7,437 projects then indexed had several sections.
  - A result with one section is unchanged: its links follow the abstract in one row.
  - A link to a record's own document (a paper, thesis, post or listing) names the record's source and year ("NURJ 2015 post", "Thesis 2015") unless it sits under a section heading that names them, where it reads "Post", "Thesis". A card with one record used to leave them out too, as its tags give them, but "Paper" or "Post" alone did not say what it led to. A link to a page listing many records always names it: "SURG 2015 winners", "Economics honors theses, 2016–17", "MMSS thesis library (paper unavailable)".

## Feedback form

- The search page also puts the form's first question to a visitor once, among the results (`Ask`): when they come back from a link they followed out of a result, or when a query's results have been on screen for 20 seconds; never on arrival or while they type. It goes in below what is in view, so nothing being read moves. One tap answers it, and a text box follows for whoever has more to say. A browser that has given feedback is not asked again, and one that saw the question is not asked for 12 weeks; the browser's `localStorage` remembers both. The query log records when the question came into view and when it was closed unanswered (`ask` and `dismiss` events), which is what its answers are counted against.
- Where no projects match, the notice links to the form with "No" chosen.
- On a phone the form opens in the page, under the header, since over the page it would hide the results it is about; elsewhere it is a dialog.
- A response is sent in parts: each tapped answer as it is given, what is typed 0.6 seconds after the last keystroke, and everything on Send. The parts carry one random id and make one row, so a form left without pressing Send is stored as far as it got; beside Send the form says "Saving…" and then "Saved". A response still being written is kept in the tab's `sessionStorage`, so closing the form or reloading loses nothing.

## Link previews

A link to any page of the site, shared in iMessage, Slack or the like, shows one picture: `frontend/public/card.png`, the wordmark over "Search 7,500 Northwestern undergraduate research projects since 1980", named in each page's head (`prerender.CARD`). Without one, iMessage showed only the title and address in a small pill, beside a stand-in compass for an icon. Its icon is now `frontend/public/apple-touch-icon.png`, since it seemed not to read the SVG favicon.

- `design/card/draw.py` draws both. The card says the number of projects rounded down to a hundred, as the header does, so draw it again when the index passes the next hundred.
- Following a designer's review, the card's wordmark is a warm black (#211C18) rather than the site's faintly violet text colour, and is centred by its ink rather than its box, since an italic leans: it stands 14px right of where its box would.
- Apple keeps a link's preview once fetched, so test a change with a link it has not seen (`prowl.nu/?v=2`).

## Footer

Every page ends with "Built by Ishan Mukherjee", linking to ishanjmukherjee.github.io, centred under a rule across the column (`Footer` in `frontend/src/App.tsx`), for visitors who want to know who made the site or have something to say about it. It sits below the page numbers, in the byline's grey at the metadata size. Set flush left without the rule, it read as a stray caption.

## Wordmark

The site's name in the header is drawn, not set in a typeface. `design/wordmark/draw.py` draws the five letters as strokes of a broad-edged pen and writes their outline to `frontend/src/wordmark.json`, which the header renders as an SVG in the text colour (`Wordmark` in `frontend/src/App.tsx`).

- The letters are a humanist italic, the hand scholars wrote in before it was cut as type. A pen held at 30 degrees gives the strokes their thick and thin: nothing is thickened or thinned by drawing.
- The word stands low and wide, its capital and ascender rising little over the x-height.
- The letters are spaced by eye so the white between each pair reads even (`GAPS` in `draw.py`); the P's bowl reaches over the r.
- Strokes that begin at the top are cut on one rising line and entered by a wedge. Strokes that end on the baseline are cut flat, all but the last: the l keeps the pen's exit, the one flourish in the word.
- To change the drawing, edit the numbers in `draw.py` and run `uv run --with numpy --with shapely python design/wordmark/draw.py`. The docstrings of `draw.py` and `pen.py` say what each number moves. Check the result in the header at its real size, 40px tall on a desktop and 30px on a phone, before judging it enlarged.
