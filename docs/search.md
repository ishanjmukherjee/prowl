# Search

The decisions behind how search reads a query, ranks for it and files projects. `backend/search.py`, `backend/people.py` and `backend/pipeline/` say how.

## Quoted phrases

Double quotes, straight or curly as phones type them, search for a phrase. Single quotes don't, since most are apostrophes (O'Brien, don't).

## Acronyms

A card's `acronyms` say what one project means by its letters. Search used to expand them in every query, so one abstract's "antibiotic resistance (AR)" made every "ar" a search for antibiotic resistance, and one card's MARS made "mars rover" a search for Multivariate Adaptive Regression Splines. A vote between cards couldn't catch this, since most keys rest on a single card.

So the cards only propose. Each key is judged once for the whole site, under `prompts/acronym.md`, by reading what the cards propose beside how the site's titles and abstracts write the same letters, and search reads only those verdicts (`data/generated/acronyms.jsonl`). Keys of up to three characters were judged twice and are expanded only where both readings agree, so a few with a clear leading meaning stay as typed (RBC, CSF, API, BMI). An expansion no card proposes goes in `data/overrides.jsonl`.

After new records are carded, `uv run python -m pipeline.acronyms` lists the keys to judge, and checks `data/eval/acronyms.jsonl`, queries that must gain an expansion or stay as typed. Until a key is judged it isn't expanded.

## Fusing the two rankings

Until December 2026 every query was fused by rank (RRF, each side at equal weight). On the judged topics (`docs/eval.md`) the dense side alone then did as well as the two fused, so BM25 was earning nothing there, while a name that isn't pinned was found by BM25 alone. `eval_fuse` sweeps the alternatives on the topics with the names and known-item checks as floors, and its docstring has the bar a change is held to.

- Fusing by score, the dense side at 0.8, took nDCG@10 from 0.70 to 0.74 and R@20 from 0.60 to 0.63 over the 55 topics with answers (p < 0.001 each, 39 topics up on nDCG@10 and 15 down), and the worst phrasing's R@20 from 0.48 to 0.55. Any weight from 0.65 to 0.9 gained, and so did three ways of scaling the dense score (from its lowest, from its median, from zero), so 0.8 sits on a plateau. With no BM25 at all the topics fall back significantly: it is worth a fifth of the score, not half.
- RRF with BM25 weighted down, best at about half the dense side's weight, gained about two thirds as much, and significantly less than fusing by score. RRF's constant made little difference from 5 to 200.
- Either one, applied to every query, ranked the answer lower for about 100 of the 400 surname-only searches the names set then had. A surname that the projects' text also uses ("rice") is not pinned, and only BM25 finds it. So a query that may name someone keeps the rank fusion it had.
- Which queries those are took three tries. Any query with a surname in it was too wide: 47 of the topics' 201 queries have one, and the gain halved. A one-word surname alone was too narrow: a two-word name that pins no one ("liv killian", Liv not being known as Olivia) fell from sixth to out of the first fifty. A word of someone's name that no project's text uses, or a surname alone, exempts no topic query, and of the 1,300 name queries one moved up and one down.
- Fusing name queries by score too, with BM25 weighted up, put four more names first and three fewer in the top five. That fails the bar, which lets no floor measure fall, so they stay on ranks.
- The two method topics that fell furthest ("text analysis political speeches", "field experiment randomized controlled trial") are both searches for a technique. Nothing was done for them.

## Words no project uses

A misspelled word gave BM25 nothing to match, so it ranked on the rest of the query and half the fused first page was about half the query. On the topics' 21 misspelled queries nDCG@10 was 0.59, against 0.87 for the same queries spelled right. Such a word is now read as one the projects use, and with the fusion above that is 0.84.

- Fusing by score did part of this on its own (0.74), since a BM25 side with one word of two no longer has half the say. Weighting BM25 down by the share of the query's words it knows was tried before that and reached 0.77 at best.
- A corrected word takes the typed one's place in the whole search: both sides rank the corrected query, and where results end is decided on it. At first only BM25 read the guess and the rest read the query as typed, so that a wrong guess could reorder results and add none; that was when guesses were often wrong and never shown. With real words left alone and the page saying what it searched (both below), it made the page say "results for sleep and memory" over results that were not that search's: 83 a misspelled query on average, against 127 for the same queries spelled right. Searched whole, it is 114, and the misspelled queries' results as shown go from nDCG@10 0.81 and R@20 0.65 to 0.84 and 0.69. Over 21 queries that gain is not significant (p = 0.28 on the whole ranking); the names and known items did not move.
- Appending the guess to what the dense side embeds, as an acronym's expansion is, was tried first and did slightly worse than leaving the typed query (0.79 against 0.82). Putting it in the word's place does better than either.
- A word that is only finished is searched whole in the same way, though the page does not say it was finished. It was first finished for BM25 alone, on the belief that the dense side makes sense of the start of a word. Measured on each topic's keywords less their last two letters, the dense side does no better with the stub: searched whole, the results as shown went from nDCG@10 0.72 and R@20 0.58 to 0.75 and 0.61 (0.79 and 0.63 with the word typed out), none of it significant over 45 queries, and nothing else moved. So there is one rule, and results change less as a word is finished.
- A word is completed before it is corrected: most searches are read while still being typed, and "evanst" is Evanston unfinished, not Evans misspelled. On each topic's keywords less their last two letters, completing took P@10 from 0.58 to 0.60.
- Words under six letters are not corrected. At four and five the guesses included "norse" as "noise", "typos" as "types" and "fmir" as "fair", and one known item lost its first place.
- The projects' own words cannot tell a misspelling from a real word they happen to lack, and as first written this read "deadline" as "headline", "esports" as "sports" and "spaniard" as "standard": of the English words that no project uses, about a quarter were read as some other word. So a word in a list of English words is left as typed (`pipeline.fetch_words` has what the list is made of and why). None of the topics' misspelled words is in the list, so their scores did not move, and of the half-typed queries one changed, for the better.
  - A dictionary alone was not enough: SCOWL has no "esports", "snapchat" or "fortnite". A frequency list has them and every common misspelling too, so its words count only above a frequency that the misspellings tried all fall under.
  - What neither list holds is still guessed at: a rarer coinage, or the surname of someone who is not in the collection ("kowalczyk" is read as "korajczyk").
- The site says what it searched, and takes it back when asked: the answer lists each word read as another (`read`), the page gives the query as corrected over the results, and `verbatim=1` searches with every word as typed (`docs/frontend.md`). That also stops a misspelled name from pinning the person it resembles, or the link would change nothing for "kowalczyk", whose five results were Korajczyk's by the pin alone.
- The lists' licenses ask for credit, which the head of `data/words.txt.gz` gives: SCOWL's that its copyright notice go with copies, wordfreq's data CC BY-SA 4.0.

## Where results end

The dense side scores every project for every query, so search used to return every project with vectors whatever was typed. A query's results are now the projects at least 50% likely to be relevant to it, by a logistic of three things search already computes (`Index.relevance` in `backend/search.py`); the rest are offered as weaker matches.

- A fixed number of results was the first idea and was dropped: "coral reefs" has a couple of dozen fair answers and "biology" over a thousand, and on judged queries each kind wanted a different number (about 200 for field names, 50 for narrow questions, 10 for a person's name).
- A threshold on the dense score alone fails too: good answers to some queries score lower than wrong ones to others ("Philosophy of Lovecraftian Fiction" scores higher for "cosmology" than most relevant projects do for "event study"). How far a project falls below the query's best is what lets one threshold serve every query.
- Word coverage is weighted by IDF, since plain coverage let "study" carry "event study" to hundreds of projects. A phrase-match feature and gradient boosting were tried and added nothing.
- Fitted only on queries written for the purpose, the weights did worse on gibberish than on anything else, giving "asdkjh qwe" results, until queries with no good answers were judged too.
- Fitted without the queries from the query log and scored on them, the cutoff beat the best fixed number of results on what was asked for (F1 0.37 against 0.34) and roughly tied it on fair results (0.38 against 0.37), with a median of 73 results against 100. Its weakness is method phrases the dense side reads word by word: "natural experiment" and "event study" keep hundreds of projects on nature, experiments, events or studies. Quoting the phrase fixes it today.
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
