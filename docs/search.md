# Search

The decisions behind how search reads a query and files projects. `backend/search.py`, `backend/people.py` and `backend/pipeline/` say how.

## Quoted phrases

Double quotes, straight or curly as phones type them, search for a phrase. Single quotes don't, since most are apostrophes (O'Brien, don't).

## Acronyms

A card's `acronyms` say what one project means by its letters. Search used to expand them in every query, so one abstract's "antibiotic resistance (AR)" made every "ar" a search for antibiotic resistance, and one card's MARS made "mars rover" a search for Multivariate Adaptive Regression Splines. A vote between cards couldn't catch this, since most keys rest on a single card.

So the cards only propose. Each key is judged once for the whole site, under `prompts/acronym.md`, by reading what the cards propose beside how the site's titles and abstracts write the same letters, and search reads only those verdicts (`data/generated/acronyms.jsonl`). Keys of up to three characters were judged twice and are expanded only where both readings agree, so a few with a clear leading meaning stay as typed (RBC, CSF, API, BMI). An expansion no card proposes goes in `data/overrides.jsonl`.

After new records are carded, `uv run python -m pipeline.acronyms` lists the keys to judge, and checks `data/eval/acronyms.jsonl`, queries that must gain an expansion or stay as typed. Until a key is judged it isn't expanded.

## Where results end

The dense side scores every project for every query, so search used to return every project with vectors whatever was typed. A query's results are now the projects at least 80% likely to be relevant to it, by a logistic of three things search already computes (`Index.relevance` in `backend/search.py`); the rest are offered as weaker matches.

- A fixed number of results was the first idea and was dropped: "coral reefs" has a couple of dozen fair answers and "biology" over a thousand, and on judged queries each kind wanted a different number (about 200 for field names, 50 for narrow questions, 10 for a person's name).
- A threshold on the dense score alone fails too: good answers to some queries score lower than wrong ones to others ("Philosophy of Lovecraftian Fiction" scores higher for "cosmology" than most relevant projects do for "event study"). How far a project falls below the query's best is what lets one threshold serve every query.
- Word coverage is weighted by IDF, since plain coverage let "study" carry "event study" to hundreds of projects. A phrase-match feature and gradient boosting were tried and added nothing.
- Fitted only on queries written for the purpose, the weights did worse on gibberish than on anything else, giving "asdkjh qwe" results, until queries with no good answers were judged too.
- Fitted without the queries from the query log and scored on them, the cutoff beat the best fixed number of results on what was asked for (F1 0.37 against 0.34) and roughly tied it on fair results (0.38 against 0.37), with a median of 73 results against 100. Its weakness is method phrases the dense side reads word by word: "natural experiment" and "event study" kept hundreds of projects on nature, experiments, events or studies at the first cutoff, and still keep many. Quoting the phrase fixes it today.
- The weights are fitted to Sonnet's "fair or better", but the cutoff is set on the ranking eval's topics (`eval_cutoff topics`), where both of two other judges must call a project what was asked and every project was screened, so recall there is counted, not estimated. At the first cutoff, 50%, a topic phrasing kept 99 projects at the median where 13 were relevant and 75 fair, and the topics no project answers kept 66. The cutoff is where F2, which counts recall twice as much as precision, levels off: a project left out costs the searcher more than one shown below the good ones costs them a glance, but a list meant to be sorted by date has to be good as a whole. From 0.75 to 0.85 F2 hardly moves, and the query log's searches lose recall faster at the high end, so it is 0.8: in December 2026 that kept 39 at the median, three in four of them fair or better, with 77% of the relevant projects (from 88%), and 20 for topics with none (from 66), and gibberish and "the" kept nothing.
- What the 0.8 cutoff leaves out of the topics' relevant projects was read, and the fixes within the cutoff tried and dropped. Six topics (Northwestern and Evanston, economics outside the US, human neuroscience, ethnography abroad, fieldwork in Africa, field experiments) make three fifths of the misses: their relevance is where or with whom the work was done, which the text seldom makes its subject, and most of their misses rank past 300, so no cutoff reaches them. Questions ("why do people find things funny") make most of the rest: the projects they miss are kept for the same topic typed as keywords, but a lower cutoff for questions, even told which queries are questions, let in wrong results as fast as right ones. Keeping at least the top 10 to 30 once a query has results, measuring the gap from the 3rd to 10th best project rather than the best, and a feature for being filed under the disciplines of the query's top results each lowered F2 or left it level, and the last kept more for topics no project answers.
- Refitting the weights on the topics instead was tried and dropped. At the same number of results the refit kept the same projects as the current weights at a higher cutoff (31 against 30 kept, recall 0.76 against 0.74), so the weights were not what was wrong, only where they were cut; and a refit on topics alone, all of which mean something, weighs the dense score itself less and gave gibberish results again.
- A cross-encoder reranker's score as a fourth input was tried in December 2026 and dropped. To decide where results end it must score every project a query might keep, hundreds for "event study", and Ettin rerankers took 5 to 12ms a pair for the 17m and 32m models and 60 to 430ms for the 150m and 1b on a 4-core CPU. They also read worse than the dense side: across the judged queries the dense score put a relevant project above an irrelevant one 96% of the time, the 17m and 32m models 81 to 86%, and adding their score cut the fit's held-out log loss by 1 to 2%. On "event study" no size read the phrase much better than chance (0.62 to 0.71 against the dense side's 0.17). What worked was saying what the phrase means in the text the query is embedded as: with "event study" followed by a sentence defining the method, the dense side's 0.17 became 0.93, the results fell from 291 to 136, and their estimated precision rose from 0.21 to 0.81; "natural experiment" went from 0.29 to 0.65 and from 549 results to 164.
- `eval_cutoff fit` refits the weights after the index or cards change, and prints them for `RELEVANCE`. The judgments are Claude Sonnet's under `prompts/relevance.md`, run through the `claude` CLI on `fire-lightrail` rather than agy, so that every set is graded by the same judge; they are not in `data/provenance.jsonl`.

## Names

- When a query names a person, their projects come first, and the name that matched is marked on each, so a visitor sees why a project they didn't search for by topic came first, and which of several people with that name it is.
- Every name on a result searches for that person, except a name of one word, an advisor some list names by surname alone. Following one isn't logged as a click on the result.
- Thesis advisors that their lists name by surname alone are given first names in `data/overrides.jsonl` only where they are the only advisor of that surname in the data. Dacey, Kamal, Hu and Chen aren't, and stay as printed.
- `data/eval/names.jsonl` predates name search over theses and NURJ papers, so many of its queries that no longer find their answer first find the same person's thesis or paper above it.

## Disciplines

Every project is filed under one to three of 37 disciplines, the main one first, by reading its records and cards under `prompts/discipline.md`. The list is shorter than Northwestern's majors, which split music into eight and leave out medicine and public health, where much of the lab work sits, and every discipline holds at least about a hundred projects.

- Filing through the cards' fields was tried first and dropped: it gave more disciplines a project than direct readers did, a quarter of them ones neither reader gave ("statistics" on a political science thesis that runs regressions).
- Readers agree on the main discipline far more than on the rest. A quarter of the projects were read twice and keep only the disciplines both readers gave; the rest were read once, so a second or third discipline there is one reader's call.
- Of the departments the sources print for a filed project, 92% have their discipline among the project's and 86% as its main one. The rest are mostly work outside its department's field, which the brief says to file as the work.
- A project whose records change after filing is pending, and has no discipline until read again: `uv run python -m pipeline.disciplines` exits 1 while any is, `--batches` writes them for readers and `--merge` adds the verdicts. The server refuses to start with any pending, so a deploy can't go out with unfiled projects.

Choosing several disciplines keeps projects filed under any of them, those under all of them first. Visitors who chose two expected only the projects under both, but most pairs share few or none, so the rest still follow. No counts are shown.

## Source and year filters

A project matches if one of its records is from a chosen source and in the chosen years, so "Expo, 2024" keeps a 2023 SURG grant presented at Expo 2024, and "SURG, 2019" drops a 2018 grant written up in NURJ in 2019. The Grants filter (`source=surg`) keeps AY URG grants with the SURG grants, so both tags set it.

The year menus read "1980 to 2026" until narrowed, with no label before them: the years say what the menus are. "Any year to Any year" looked like two blank fields, and "Earliest to Latest" didn't say they were years; the search sites surveyed (the DSpace thesis repositories, the Internet Archive, Zenodo, INSPIRE, OSTI) mostly show a filter's open ends as its first and last years. Choosing 1980 or 2026 opens that end again, so the link carries no bound that filters nothing. The open ends aren't greyed, which would read as a placeholder or a disabled menu; an end that narrows is in the accent, as a chosen chip is.
