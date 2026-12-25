# Ranking eval

The decisions behind how ranking is measured. `backend/eval_judge.py` says how topics are judged and `backend/eval_rank.py` how a ranking is scored on them.

The older checks stay beside it: `eval_names.py` for name search, and `eval_topics.py` for known items and what each source takes of broad searches. In December 2026 the known items were found first 93% of the time, so they show a change that breaks something and not one that improves anything.

## What it was designed from

A pilot in December 2026 ran 13 searches written for it against the 7,557 projects then indexed. Claude Haiku 5.5 read every project for each search, and Claude Sonnet 5.5 and Gemini 3.7 Flash graded what it kept and the top 50 of the hybrid, BM25 and dense rankings. The pilot's judgments were not kept: it was run through OpenRouter, before the corpus gained the Academic Year grants, and the eval's own judges have since read everything again. What it found shaped the eval:

- The first page was already good, 7.4 relevant results of 10 on the ten searches with answers, so a measure of the first page has little room to move. The room is further down: a search had 18 relevant projects at the median (5 to 59), and the ranking had 63% of them in its top 20 and 84% in its top 50.
- Judging only what the site's ranking returns picks the wrong winner. With judgments for the hybrid ranking's top 10 alone, hybrid beat the dense half on its own, 0.74 to 0.66 relevant in the top 10. With every project judged, dense alone led, 0.83 to 0.74, and was at least as good on each of the ten. Ten searches don't show that dense is better; they show that a ranking can only be compared with another on judgments neither of them chose.
- Pools would not have been enough either. The top 50 of all three rankings held every relevant project for seven of the ten searches, and missed 19 of 59 for "immigration policy research".
- Reading everything is cheap at this size. The screen kept 210 of the 211 relevant projects that the rankings had found, for $0.13 a search at API prices.
- A page of relevant projects is not a page of advisors. "professors who study sleep and memory" returned nine relevant projects in its top ten, six of them from one lab and three naming no advisor: two advisors, of the six the collection has for it. Over a quarter of relevant projects named none.
- Two of the 13 searches had no relevant project ("crispr zebrafish", "predicting volcanic eruptions"), and the site showed a full page for each.
- A search that sets a condition fails differently: "economics thesis not about the united states" had 237 relevant projects and two in its top ten.

## Topics

- The first topics were written by the model that built the eval, from a field and a kind of searcher and never from a project, since a query written from a document shares its words and flatters whatever ranking matches words. They are not from the query log: nearly every search in it is the site's own testing. Topics from students, written before they have seen the site, are still to be collected (`ROADMAP.md`).
- Each topic is typed three or four ways because how a need is phrased moves scores more than which system answers it (Bailey et al., SIGIR 2015). A ranking is scored on the mean of the phrasings, with the worst beside it.
- Topics that no project answers are wanted, not a mistake in the set: a collection this small often has nothing, and the searcher who is told so is better served than one shown ten near misses. They can't be chosen in advance; a topic becomes one when its judging finds nothing. The first set's were written on subjects thought likely to be missing.
- t071 to t119 were added in December 2026, by a model again, for two more searchers (an instructor and a journalist) and for method and constraint topics, of which there had been six each. Each was checked against every query already in `data/eval/`, so none repeats one.
- The fusion weights and the cutoff were chosen on t001 to t060 alone. Score the later topics by themselves before sweeping on all of them: until then they are the only ones that can say whether those choices hold on topics they were not made on. Figures in these docs that name 55 topics with answers are from the first 60.
- The "hiring" topics are professors looking for a research assistant, mostly by skill (cell culture, archives, Spanish) and not by subject. They were written by a model in December 2026, like the first set. They are kept out of every mean and sweep, so scores before and after them compare.
- Such a searcher can only use a student who is still here, which no grade says: the brief tells judges that a project's age is not theirs to weigh. So recency is in the measure and not the judgments (`eval_rank`, "students"), and the measure works on every topic already judged.
- Who is still here is a guess. Only the Leopold lists give a recent student's class; for the rest it is a record from the last two years and no honors thesis, which counts seniors who presented at Expo and have left. SURG's winners, who would be the best to hire, aren't published after 2024 (`docs/sources.md`).
- On the 55 topics with answers, 38 had such a student, 144 in all. The ranking put 44% of them in its top 20, against 67% for the same results newest first and 66% for the last two years alone. The site already has both, so measure a recency bias in the ranking against them.
- No topic may be an example in the judges' briefs, which would tell them how to grade it; check `prompts/eval_screen.md` and `prompts/eval_grade.md` when adding topics. Until December 2026 the briefs used t001 (sleep and memory), t017 (gentrification in Chicago) and t055 (economics outside the US), and named t056's condition. Those four were judged so, and their grades were kept, as the hints were small.

## Judges

- A project counts only if both judges give it a 2 or more. Models call more things relevant than people do (Alaofi et al., SIGIR-AP 2024, found GPT-4's "relevant" right 56% of the time, and its "not relevant" far more often), so the doubt is on the positive side, and two families of model share fewer habits than two models of one.
- A 1 counts for nothing because that is where judges differ: of the pilot's 1,099 disagreements, 882 were between 0 and 1. At the line between 1 and 2 the pilot's judges had a kappa of 0.85.
- The judges read what a result shows and never the card. The cards are what the ranking reads, and a model wrote them: a judge that read them would be grading the ranking's own evidence (Balog et al., SIGIR 2025, on judges that share a model with the ranker).
- Claude Opus 5.5 is the first judge and not Sonnet 5.5. Both graded the first topic's 248 projects at medium effort beside Gemini 4 Neon: Opus and Gemini agreed on which were relevant for all 248 (25 relevant), while Sonnet gave two of those a 1.
- Gemini grades only what Claude did not rule out. Grading one topic in full took five points of Antigravity's five-hour limit and two of its weekly one, which 60 topics would not fit in. Nothing is lost to the scores: both must give a 2, and of the 2,199 projects the pilot's Claude judge gave a 0, its Gemini judge gave a 2 to one. A tenth of the 0s are graded anyway, to keep that measured: over the first judging of the 60 topics that was 780 projects, and Gemini gave none a 2.
- Claude's safety filter declines some batches of biology abstracts, whatever is asked about them ("Haiku 5.5 can't help with this", marked `[bio]`). A declined batch is not asked again or reworded. A screen batch goes to Gemini instead; projects in a declined grading batch keep Gemini's grade alone, with a line in `data/eval/grades.jsonl` that has no grade. Haiku's filter declined one screen batch in 196, the same one for every topic; Opus's declined no grading batch.
- A ranking is scored whole. Search now ends a query's results where its projects stop being likely to be relevant and puts the weaker matches after them (`docs/search.md`, "Where results end"), and its cutoff, though not its weights, is set on these topics (`eval_cutoff topics`).
- The judges have not been checked against a person. `eval_judge label` is for that; until someone has used it, the scores say how rankings compare and not how good any of them is.
- The screen misses about one relevant project in a hundred, and the pools catch those the rankings return. Of the projects in some ranking's top 50 that the screen had left out, 5,519 over the 60 topics, Opus gave 22 a 2 or more, beside 2,020 among those the screen kept. That is why the pools are as deep as the scoring: a ranking's results are graded whatever the screen made of them.
- A relevant project that the screen and every ranking miss would be invisible, and none was found. Sonnet 5.5 screened the whole collection again for two topics (immigration policy and fMRI), reading whole abstracts where Haiku reads their first 350 characters. It kept 131 projects that Haiku had not and no ranking had returned, and Opus gave none of them a 2. Two topics can't rule such projects out for the rest.
- A project is judged again only when what a result shows of it changes: its titles, sources, advisors or abstract, whichever title leads and in whatever order the advisors come. In December 2026 a linked project took the title its work ended with where it had led with another of its records' (`docs/frontend.md`, "Projects with several stages"). The text 797 projects had been judged on then differed from what they showed, all in which of the same titles led and 15 also in the order of the same advisors, and none in what it held. Their grades were kept, and the key that says a project has changed was made to ignore that order, which rewrote every key in `corpus.jsonl` and `grades.jsonl` once.

## Tuning on it

`eval_fuse` sweeps search's ranking constants over the topics, and the fusion and the reading of misspelled words were first chosen with it in December 2026 (`docs/search.md`).

- The topics alone would have chosen wrongly. No topic is a name or one project's wording, and the setting that did best on them alone ranked the answer lower for about 100 surname searches. So every sweep scores the names set and the known items too, to be weighed against what the topics gain. Neither rules a setting out: a fall can be the check's own mistake.
- A gain has to hold on topics the choice did not see, and at the settings either side of it. With 55 topics a sweep's best point is partly luck: the differences that reached significance here were about 0.01 and more, and a finer grid would only find noise to fit.
- The topics were written by a model, in fluent phrasings that may suit the dense side more than a student's searches would. The fusion now leans on that side, so sweep it again when students' topics are in.
- The names set was cut from 1,300 queries to 500, the leading rows of each of its samples. A name of two words is pinned, so its queries found their answer whatever the ranking: over the 49 settings of an RRF grid, 9 of the 800 two-word queries moved at all, against 126 of the 400 surname-only ones. A run on the VM went from three minutes to under a minute and a half.
- The topics score the whole ranking and not where results end. The sweep's changes were also scored on the results as shown, at the 50% cutoff of the time, and gained the same there.

## What reading costs

Claude Code and Antigravity are used on subscriptions, so the cost is in limits, and `uv run python -m pipeline.agy report` gives it in list-price dollars and points of each limit.

- Claude Code writes every prompt to its cache, which costs twice what reading the prompt once does and saves nothing when no two prompts share a beginning. `pipeline.claude_code` turns the cache off.
- A run leaves a fifth of Claude Code's five-hour limit unused, since the account is also worked from, and Antigravity's none.
- Antigravity also serves Claude Opus 5.5, on a limit of its own, and its grades matched Claude Code's on the batch tried. That batch of 20 projects took four points of the five-hour limit and two of the weekly one, so the limit holds too little to judge with.
- The dollars for Haiku's screening are as Claude Code reports them, which works out at $0.10 and $0.50 a million tokens in and out. That is a tenth of what Haiku 4.5 listed at and was not checked against a price list, so trust the points of the limits over the dollars there.
- Antigravity's weekly limit for Gemini is the tightest. Gemini's share of the 60 topics, grading what Opus had not ruled out and screening the batches Haiku declined, took about three fifths of a week's, where everything Claude Code did took about a quarter of its week's.
