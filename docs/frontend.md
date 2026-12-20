# Frontend

The decisions behind how results and the controls around them look and behave. `frontend/src/App.tsx` says how.

## Nothing moves under the reader

Results update as a visitor types, so whatever is on screen must stay put: the discipline row keeps one line and its height whatever is chosen or offered, the list of all disciplines doesn't scroll the page while it is open, and the feedback question goes in below what is in view.

## A word read as another

When the search matches a word other than the one typed (`docs/search.md`), the line that counts the results says so in the words Google uses, which visitors already know: "62 results for memory. Search instead for memroy", and after that link is taken, "62 results. Did you mean memory?".

- It first explained itself ("No project uses “memroy”, so “memory” was matched instead"), which was too long to take in at a glance and wrapped on a phone.
- Only the words that changed are named, where Google repeats the whole query: the line must fit on a phone beside the count.
- The word matched is slanted and heavier, as Google's is, so that the eye lands on what differs from the word typed.
- It goes in the count's line and not in one of its own, which would push the results down and up as a visitor types.
- The word matched is a link that puts it in the query in the visitor's place. That searches better than leaving the misspelling, since only the word side of the search reads the guess and both sides read the corrected query.
- "Search instead for" searches again with `verbatim=1` in the address, as Google's link adds `nfpr=1`, and lasts until the query is edited. No project uses the word, so it cannot find the word itself: it gives the search without the guess, the same results in another order for a topic, and for a name the results without the person it was taken for.
- A word the search only finished ("evanst" as "evanston") is not named. Results come as a visitor types, so nearly every search passes through unfinished words, and finishing one is what they expect.

## Disciplines

- The disciplines on a result are plain grey words, not tags. A tag is what a source says of the project; the disciplines are Prowl's own filing, the one thing on a result that no source prints.
- A count chip for an area less one discipline ("Social sciences, 9 of 10") was considered and left out: it needs a threshold at which chips fold into it, and chips would then change as they are clicked.
- `frontend/src/disciplines.json` is a copy of the backend's list, which `pipeline.disciplines` refuses to run without, and an area's name in a link (`area=social-sciences`) is spelled by one rule in both `pipeline.disciplines` and the frontend. Change them together.

## Weaker matches

A query's results stop where its relevant projects do (`docs/search.md`), so a visitor who wants more must be able to get them: the weaker matches are offered after the last result, and in place of "No projects match" when nothing matches well. Showing them keeps the visitor on the page they were on rather than starting again, and a new query leaves them out again.

They follow the results as a part of their own, under a "Weaker matches" heading like the parts of a search over several disciplines, and are not mixed in where the ranking puts them: mixed in, the visitor could not tell which results the search stands behind. The count over the results is of those alone, so "16 results" means what the search found; with the weaker matches shown it names both and offers to leave them out.

## Order of results

A query's results can be put newest first, by a switch beside their count; best match stays the default. Sorting by date is worth having only because results now end where the relevant projects do: over the whole ranking it would open on this year's least relevant projects. The weaker matches, when shown, are sorted after the results rather than among them, for the same reason they follow them at all. The order lasts over new queries, as the filters do, while showing the weaker matches does not: it answers one query. The switch is not shown when browsing, which is newest first already, and the discipline chips stay those of the best matches, so they don't move when the order changes.

## Links on results

A link to a record's own document names its source and year ("NURJ 2015 post", "Thesis 2015") unless a section heading above it already does: "Paper" or "Post" alone didn't say what it led to. A link to a page listing many records always names the page ("SURG 2015 winners").

## Feedback

The question is put once, among the results, after the visitor has had something to judge: on coming back from a link out of a result, or after a query's results have been on screen for 20 seconds. Never on arrival or while typing. A browser that answered isn't asked again, and one that saw the question isn't asked for 12 weeks. Its answers are counted against the query log's `ask` and `dismiss` events.

On a phone the form opens in the page, since over the page it would hide the results it is about.

## Link previews and the wordmark

`design/card/draw.py` draws the link preview (`card.png`) and the iPhone icon, and `design/wordmark/draw.py` the wordmark; their docstrings say how to run them and what was decided by eye. Redraw the card when the index passes the next hundred projects. Apple keeps a link's preview once fetched, so test a change with a link it hasn't seen (`prowl.nu/?v=2`). Judge the wordmark in the header at its real size, 40px tall on a desktop and 30px on a phone, not enlarged.

## Footer

"Built by Ishan Mukherjee" sits under a rule across the column, and its link to ishanjmukherjee.github.io opens in a new tab, so a visitor keeps their search. Flush left without the rule, it read as a stray caption.
