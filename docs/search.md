# Search

The decisions behind how search reads a query, ranks for it and files projects. `backend/search.py`, `backend/people.py` and `backend/pipeline/` say how.

## Quoted phrases

Double quotes, straight or curly as phones type them, search for a phrase. Single quotes don't, since most are apostrophes (O'Brien, don't).

## Acronyms

A card's `acronyms` say what one project means by its letters. Search used to expand them in every query, so one abstract's "antibiotic resistance (AR)" made every "ar" a search for antibiotic resistance, and one card's MARS made "mars rover" a search for Multivariate Adaptive Regression Splines. A vote between cards couldn't catch this, since most keys rest on a single card.

So the cards only propose. Each key is judged once for the whole site, under `prompts/acronym.md`, by reading what the cards propose beside how the site's titles and abstracts write the same letters, and search reads only those verdicts (`data/generated/acronyms.jsonl`). Keys of up to three characters were judged twice and are expanded only where both readings agree, so a few with a clear leading meaning stay as typed (RBC, CSF, API, BMI). An expansion no card proposes goes in `data/overrides.jsonl`.

After new records are carded, `uv run python -m pipeline.acronyms` lists the keys to judge, and checks `data/eval/acronyms.jsonl`, queries that must gain an expansion or stay as typed. Until a key is judged it isn't expanded.

## Fusing the two rankings

Until December 2026 every query was fused by rank (RRF, each side at equal weight). On the judged topics (`docs/eval.md`) the dense side alone then did as well as the two fused, so BM25 was earning nothing there, while a name that isn't pinned was found by BM25 alone. `eval_fuse` sweeps the alternatives on the topics with the names and known-item checks beside them, and its docstring has the bar a change is held to.

- Fusing by score, the dense side at 0.8, took nDCG@10 from 0.70 to 0.74 and R@20 from 0.60 to 0.63 over the 55 topics with answers (p < 0.001 each, 39 topics up on nDCG@10 and 15 down), and the worst phrasing's R@20 from 0.48 to 0.55. Any weight from 0.65 to 0.9 gained, and so did three ways of scaling the dense score (from its lowest, from its median, from zero), so 0.8 sits on a plateau. With no BM25 at all the topics fall back significantly: it is worth a fifth of the score, not half.
- RRF with BM25 weighted down, best at about half the dense side's weight, gained about two thirds as much, and significantly less than fusing by score. RRF's constant made little difference from 5 to 200.
- Either one, applied to every query, ranked the answer lower for about 100 of the 400 surname-only searches the names set then had. A surname that the projects' text also uses ("rice") is not pinned, and only BM25 finds it. So a query that may name someone keeps the rank fusion it had.
- Which queries those are took three tries. Any query with a surname in it was too wide: 47 of the topics' 201 queries have one, and the gain halved. A one-word surname alone was too narrow: a two-word name that pins no one ("liv killian", Liv not being known as Olivia) fell from sixth to out of the first fifty. A word of someone's name that no project's text uses, or a surname alone, exempts no topic query, and of the 1,300 name queries one moved up and one down.
- Fusing name queries by score too, with BM25 weighted up, put four more names first and three fewer in the top five. They stayed on ranks.
- The two method topics that fell furthest ("text analysis political speeches", "field experiment randomized controlled trial") are both searches for a technique. Nothing was done for them.

## The query model

The index is embedded with voyage-4-large. Queries were embedded with voyage-4-nano, which shares its space, on the server's CPU until large was measured against it on 31 December 2026 and taken up for ranking better. Voyage publishes large's tokenizer but not its weights, so large is a call to its API from every machine. The API doesn't serve nano, which still runs on the server for when large can't be had (`backend/query_vectors.py`).

- Large is for every search, whoever makes it. Keeping it to typed searches, to spare the cost of crawlers, was considered and dropped: a shared link would then open on another ranking than the one shared, and `/api/search` answers agents working for a person.
- What holds the cost down is that a query is embedded once. In two weeks of the log, 110,272 searches that pages opened on had 3,348 distinct queries between them, and the most new ones in a day was 1,085. That log left out the bots that say what they are. The server's access log, sampled over 60 hours at the end of December, had every crawler in it, and 738 distinct queries in 6 hours of samples, most of them people's names, which run out: under 3,000 a day, against a limit of 10,000.
- The limit is one count for everybody. Two, so that a crawler opening pages couldn't use up what people type with, were considered and dropped: a query typed once the typed count was spent would have ranked by nano for whoever typed it, and by large for whoever they sent it to. That can still happen when Voyage fails or the limit is reached, and is accepted.
- Voyage's price was $0.12 a million tokens, after 200 million free for the account, of which the index had used about 5 million.
- By default Voyage may keep what it is sent and train on it, and queries name people. The account was opted out on 1 January 2027, which can't be undone and covers what is sent from then on: it is deleted once processed. Before that it had been sent the index's texts, the evals' queries and the site's first searches. On the Terms of Service page, where the setting is, the switch is on and says "Opted Out" when it is.

Large ranks better. With every constant as it was tuned for nano, over the 116 topics with answers (`docs/eval.md`):

| | nano | large | change | topics up, down | p |
|---|---|---|---|---|---|
| P@10 | 0.602 | 0.632 | +0.030 | 53, 16 | < 0.001 |
| nDCG@10 | 0.727 | 0.763 | +0.036 | 73, 36 | < 0.001 |
| R@20 | 0.642 | 0.662 | +0.020 | 51, 24 | < 0.001 |
| R@50 | 0.787 | 0.807 | +0.020 | 45, 22 | < 0.001 |
| nDCG@10, every intent once | 0.686 | 0.726 | +0.040 | | < 0.001 |
| nDCG@10, dense side alone | 0.702 | 0.757 | +0.055 | 82, 31 | < 0.001 |

- Sentences gain more than keywords: nDCG@10 rose from 0.655 to 0.691 on questions and 0.738 to 0.789 on stated intents, against 0.789 to 0.809 on keywords.
- Names and known items hardly move (hit@1 0.949 to 0.948, and 0.967 to 0.984, which is one query of 61). Advisor and field coverage didn't change significantly.
- The gain is if anything understated. The judged pools were drawn from rankings that used nano, and large's results were not graded first: 16 distinct topic and project pairs in its top 20s have no grade and count as wrong, and 343 in its top 50s, where nano has none.
- The dense side's weight needn't change: 0.9 was level with 0.8, and 0.7 and 1 were worse.
- The relevance weights were refitted for large, and nano keeps its own. Under nano's weights large kept 26 projects at the median where nano keeps 34, with precision 0.46 against 0.38 and recall 0.73 against 0.76; refitted it keeps 36, with nano's precision and recall 0.79. By F2 the two are level (0.653 and 0.650, against nano's 0.636), so the refit is for recall and for keeping the weights those the judgments give, not for a better score. It can't better the order, which the weights don't touch: they only decide where results end, and refitting moves that point along large's own curve of precision against recall, which is flat in F2 about there.
  - Large's dense weight is the bigger, 14.73 to 13.46, only because its scores are spread less. Fitted to the same judgments, a standard deviation of dense score counts for as much with either (0.81 and 0.80), as does one of the gap (1.07 and 1.08). Large tells relevant from not a little better, an AUC of 0.919 held out against 0.915.
  - At one precision large finds more: at 0.38 a recall of 0.79 against 0.76, and at 0.50, 0.70 against 0.66. Nano under large's weights would do worse than under its own (F2 0.608). The cutoff stays at 0.8.

Large is slower everywhere, and least so in production. Each machine ran the deployed search code on the same 40 topic queries, three times over, one at a time, with no scores kept between them and the connection to Voyage kept open. Each machine was run twice. Medians in ms, a range where runs differed:

| | production (Railway, us-west2, EPYC 9655P, 4 threads) | VM (`fire-lightrail`, New York, EPYC 9554P, 2 cores) | cloud container (Xeon 2.1 GHz, 4 cores) |
|---|---|---|---|
| embedding, nano | 48 to 60 | 50 to 51 | 62 to 64 |
| embedding, large | 77 to 78 | 115 to 116 | about 90, estimated |
| whole search, nano | 118 to 138 | 78 to 79 | 95 to 99 |
| whole search, large | 148 to 165 | 144 to 146 | about 120, estimated |
| whole search, nano, p90 | 147 to 206 | 91 to 95 | 187 to 239 |
| whole search, large, p90 | 178 to 215 | 162 to 166 | |
| a request Voyage refuses for want of a key | 41 to 42 | 72 | 48 to 49 |

- Query by query, large added 26 to 33 ms at the median in production and 65 to 67 on the VM. In production it was the faster of the two for 10 to 25% of queries.
- Large's time is mostly distance and Voyage's service, not the machine's CPU. voyage-4-lite, a smaller model, took 67 to 68 ms from production and 101 to 102 from the VM.
- The container had no Voyage key. Its figures for large add to its refused request what an answered one took beyond that elsewhere, 36 ms in production and 44 on the VM.
- Everything but the embedding took 68 to 76 ms in production and about 30 on the other two. Its host was busy (load 40 to 50), which may be why; it wasn't looked into.
- The longest call to large took 338 ms in production. Failed calls were retried and not counted, so this says nothing of outages or rate limits, for which search falls back on nano.

How far the timings agree:

- Between runs, medians on the VM came within 2 ms. In production the whole search moved by about 20 ms with either model and the gap between the models by 7, so compare models within a run.
- From outside, prowl.nu took 145 ms on the same 40 queries and 140 on 80 others, less a health check's time, against 118 to 138 measured inside.
- One query's time says nothing. The 40 queries' nano times ranked alike between the VM's two runs only loosely (correlation 0.56) and not at all between production's (-0.01), nor did a query's length matter much, as all are short.
- `bench_live.py` asks for each query's second page too, which the server answers from the scores it kept without embedding anything, so its median is not one of these.

## Words no project uses

A misspelled word gave BM25 nothing to match, so it ranked on the rest of the query and half the fused first page was about half the query. On the topics' 21 misspelled queries nDCG@10 was 0.59, against 0.87 for the same queries spelled right. Such a word is now read as one the projects use, and with the fusion above that is 0.84.

- Fusing by score did part of this on its own (0.74), since a BM25 side with one word of two no longer has half the say. Weighting BM25 down by the share of the query's words it knows was tried before that and reached 0.77 at best.
- A corrected word takes the typed one's place in the whole search: both sides rank the corrected query, and where results end is decided on it. At first only BM25 read the guess and the rest read the query as typed, so that a wrong guess could reorder results and add none; that was when guesses were often wrong and never shown. With real words left alone and the page saying what it searched (both below), it made the page say "results for sleep and memory" over results that were not that search's: at the 50% cutoff of the time, 83 a misspelled query on average, against 127 for the same queries spelled right. Searched whole, it is 114, and the misspelled queries' results as shown go from nDCG@10 0.81 and R@20 0.65 to 0.84 and 0.69. Over 21 queries that gain is not significant (p = 0.28 on the whole ranking); the names and known items did not move.
- Appending the guess to what the dense side embeds, as an acronym's expansion is, was tried first and did slightly worse than leaving the typed query (0.79 against 0.82). Putting it in the word's place does better than either.
- A word that is only finished is searched whole in the same way, though the page does not say it was finished. It was first finished for BM25 alone, on the belief that the dense side makes sense of the start of a word. Measured on each topic's keywords less their last two letters, the dense side does no better with the stub: searched whole, the results as shown, again at the 50% cutoff, went from nDCG@10 0.72 and R@20 0.58 to 0.75 and 0.61 (0.79 and 0.63 with the word typed out), none of it significant over 45 queries, and nothing else moved. So there is one rule, and results change less as a word is finished.
- A word is completed before it is corrected: most searches are read while still being typed, and "evanst" is Evanston unfinished, not Evans misspelled. On each topic's keywords less their last two letters, completing took P@10 from 0.58 to 0.60.
- Words under six letters are not corrected. At four and five the guesses included "norse" as "noise", "typos" as "types" and "fmir" as "fair", and one known item lost its first place.
- The projects' own words cannot tell a misspelling from a real word they happen to lack, and as first written this read "deadline" as "headline", "esports" as "sports" and "spaniard" as "standard": of the English words that no project uses, about a quarter were read as some other word. So a word in a list of English words is left as typed (`pipeline.fetch_words` has what the list is made of and why). None of the topics' misspelled words is in the list, so their scores did not move, and of the half-typed queries one changed, for the better.
  - A dictionary alone was not enough: SCOWL has no "esports", "snapchat" or "fortnite". A frequency list has them and every common misspelling too, so its words count only above a frequency that the misspellings tried all fall under.
  - What neither list holds is still guessed at: a rarer coinage, or the surname of someone who is not in the collection ("kowalczyk" is read as "korajczyk").
- The site says what it searched, and takes it back when asked: the answer lists each word read as another (`read`), the page gives the query as corrected over the results, and `verbatim=1` searches with every word as typed (`docs/frontend.md`). That also stops a misspelled name from pinning the person it resembles, or the link would change nothing for "kowalczyk", whose five results were Korajczyk's by the pin alone.
- The lists' licenses ask for credit, which the head of `data/words.txt.gz` gives: SCOWL's that its copyright notice go with copies, wordfreq's data CC BY-SA 4.0.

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
- `eval_cutoff fit` refits the weights after the index or cards change, and prints them for `RELEVANCE`. The judgments are Claude Sonnet's under `prompts/relevance.md`, run through the `claude` CLI on `fire-lightrail` rather than agy, so that every set is graded by the same judge; they are not in `data/provenance.jsonl`. Its line between a fair result and a wrong one is noisy: three batches judged again in December 2026 changed 10 of 72 grades, all between 0 and 1, about as often as Sonnet and Codex disagree, and no 2 changed. That is one reason the cutoff is set on the topics' stricter judgments rather than on these.

## Skills

A professor hiring an assistant and a student after past uses of a method both search for how the work was done. The cards were written to leave procedure out, and many abstracts mention it once, late, so most of what such searches were after ranked low or fell among the weaker matches. So a model lists what each project's student has shown they can do (`backend/pipeline/skills.py`), and search compares a query with that list as well as with the project.

- On the whole collection in December 2026, average precision rose from 0.32 to 0.48 on the ranking eval's hiring topics and from 0.48 to 0.58 on its method topics, their questions left out ("which student projects used mass spectrometry" is not how anyone who knows the term searches). On the other 90 topics it rose from 0.69 to 0.70, and searches for names and for one project's wording did not move.
- The list is asked for without guesses, but with skills the work plainly required though no one names them: that is the case the abstracts leave out.
- Projects with only a title get none. Lists tried on 92 of them were mostly guesses from the field, so a hiring search still finds these only by their titles.
- A brief that also asked for each project's main field and the names of its methods, meant to serve method searches better, did no better on them (0.68 against 0.69 on the projects it was tried on) and worse on hiring ones (0.55 against 0.59), and was dropped.
- Haiku 5.5's lists and Sonnet 5.5's were even, read blind on 24 projects and in the scores, so the cheaper reads them.
- The list is embedded whole. A vector for each skill beside it was a little better, for six times as many vectors. Giving BM25 the lists' words changed nothing.
- The cutoff was checked again with the lists and left at 0.8. It keeps 59% of a hiring topic's relevant projects, from 33%, and 83% of a method topic's, from 70%, at about the same precision or better. At 0.85 F2 is no better over all the topics and a tenth lower on the hiring ones.
- Methods few projects used are still the weak spot: "single-cell RNA sequencing" keeps over a hundred projects for a handful that did it, as everything near it in biology scores high. Ending the results where the dense scores first drop by 0.015 past the tenth took precision on method topics from 0.27 to 0.36 for 5 points of recall (on the grades from before unstated skills counted), and lost almost nothing elsewhere. It is not in search: it was the best of a dozen rules tried on the same topics, and one gap that size is close to chance.
- Nothing on a result says it was found by its list, so a visitor can meet a project for "cell culture" whose abstract never says so.

After new records are carded, run `uv run python -m pipeline.skills`, then `pipeline.embed`.

## Names

- When a query names a person, their projects come first, and the name that matched is marked on each, so a visitor sees why a project they didn't search for by topic came first, and which of several people with that name it is.
- An advisor's surname with another word pinned no one until December 2026: "professor allada" gave 4 results for an advisor of 26 projects. Two rules now pin it (`backend/people.py`), and each covers what the other can't.
  - A surname that is no word pins whatever is typed with it ("allada sleep"). Not a word means not in the list of English words and used in at most one other project's text. The list alone let "raman spectroscopy" pin an advisor named Raman, and the projects' text alone kept Allada out, as one card names the Allada lab. SCOWL's lower-case words in place of the whole list let famous names pin ("jane austen", "marshall plan").
  - A title before a surname or "lab" after it pins it though it is a word or a well-known name, as "smith", "chen" and "meade" are; about a third of advisors' surnames are in the list or shorter than its words. In December 2026 no project's title or abstract put an ordinary word that is also an advisor's surname in either place.
  - Of the 1,211 cards' queries the two newly pin, 1,195 pin the project's own advisor, 9 name another Northwestern lab or advisor, and 7 a name that is only the topic ("Moller scattering"). A famous name an advisor shares pins after a title: "dr king civil rights" puts the one project of an advisor named King first.
- A result gives each person one name, though its records print several (`backend/called.py`). Quoted phrases still find the others, and what is marked is then the name shown.
- Every name on a result searches for that person, except a name of one word, an advisor some list names by surname alone. Following one isn't logged as a click on the result.
- Thesis advisors that their lists name by surname alone are given first names in `data/overrides.jsonl` only where they are the only advisor of that surname in the data. Dacey, Kamal, Hu and Chen aren't, and stay as printed.

## Disciplines

Every project is filed under one to three of 37 disciplines, the main one first, by reading its records and cards under `prompts/discipline.md`. The list is shorter than Northwestern's majors, which split music into eight and leave out medicine and public health, where much of the lab work sits, and every discipline holds at least about a hundred projects.

- Filing through the cards' fields was tried first and dropped: it gave more disciplines a project than direct readers did, a quarter of them ones neither reader gave ("statistics" on a political science thesis that runs regressions).
- Readers agree on the main discipline far more than on the rest. A quarter of the projects were read twice and keep only the disciplines both readers gave; the rest were read once, so a second or third discipline there is one reader's call.
- Of the departments the sources print for a filed project, 92% have their discipline among the project's and 86% as its main one. The rest are mostly work outside its department's field, which the brief says to file as the work.
- A project whose records change after filing is pending, and has no discipline until read again: `uv run python -m pipeline.disciplines` exits 1 while any is, `--batches` writes them for readers and `--merge` adds the verdicts. The server refuses to start with any pending, so a deploy can't go out with unfiled projects.

Choosing several disciplines keeps projects filed under any of them, those under all of them first. Visitors who chose two expected only the projects under both, but most pairs share few or none, so the rest still follow.

## Source and year filters

A project matches if one of its records is from a chosen source and in the chosen years, so "Expo, 2024" keeps a 2023 SURG grant presented at Expo 2024, and "SURG, 2019" drops a 2018 grant written up in NURJ in 2019. SURG and AY URG grants were one filter, `source=grants`, until January 2027. That name was dropped rather than kept as an alias, so in an older link the site ignores it and `/api/search` refuses it.

The two year menus read "1980 to 2026" until narrowed, with no label before them: the years say what the menus are. (In a narrow window they are in a menu of their own, which does say "Years".) "Any year to Any year" looked like two blank fields, and "Earliest to Latest" didn't say they were years; the search sites surveyed (the DSpace thesis repositories, the Internet Archive, Zenodo, INSPIRE, OSTI) mostly show a filter's open ends as its first and last years. Choosing 1980 or 2026 opens that end again, so the link carries no bound that filters nothing. The open ends aren't greyed, which would read as a placeholder or a disabled menu; an end that narrows is in the accent, as a chosen chip is.
