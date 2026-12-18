# Ranking eval

The decisions behind how ranking is measured. `backend/eval_judge.py` says how topics are judged and `backend/eval_rank.py` how a ranking is scored on them.

The older checks stay as floors: `eval_names.py` for name search, and `eval_topics.py` for known items and what each source takes of broad searches. In December 2026 the known items were found first 93% of the time, so they show a change that breaks something and not one that improves anything.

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

## Judges

- A project counts only if both judges give it a 2 or more. Models call more things relevant than people do (Alaofi et al., SIGIR-AP 2024, found GPT-4's "relevant" right 56% of the time, and its "not relevant" far more often), so the doubt is on the positive side, and two families of model share fewer habits than two models of one.
- A 1 counts for nothing because that is where judges differ: of the pilot's 1,099 disagreements, 882 were between 0 and 1. At the line between 1 and 2 the pilot's judges had a kappa of 0.85.
- The judges read what a result shows and never the card. The cards are what the ranking reads, and a model wrote them: a judge that read them would be grading the ranking's own evidence (Balog et al., SIGIR 2025, on judges that share a model with the ranker).
- Claude Opus 5.5 is the first judge and not Sonnet 5.5. Both graded the first topic's 248 projects at medium effort beside Gemini 4 Neon: Opus and Gemini agreed on which were relevant for all 248 (25 relevant), while Sonnet gave two of those a 1.
- Gemini grades only what Claude did not rule out. Grading one topic in full took five points of Antigravity's five-hour limit and two of its weekly one, which 60 topics would not fit in. Nothing is lost to the scores: both must give a 2, and of the 2,199 projects the pilot's Claude judge gave a 0, its Gemini judge gave a 2 to one. A tenth of the 0s are graded anyway, to keep that measured.
- Claude's safety filter declines some batches of biology abstracts, whatever is asked about them ("Haiku 5.5 can't help with this", marked `[bio]`). A declined batch is not asked again or reworded. A screen batch goes to Gemini instead; projects in a declined grading batch keep Gemini's grade alone, with a line in `data/eval/grades.jsonl` that has no grade.
- The judges have not been checked against a person. `eval_judge label` is for that; until someone has used it, the scores say how rankings compare and not how good any of them is.
- What the screen misses is measured only among projects some ranking found (210 of 211 in the pilot). A project that every ranking and the screen miss is invisible to the eval. Screening a few topics a second time with a larger model would say how many there are.

## What reading costs

Claude Code and Antigravity are used on subscriptions, so the cost is in limits, and `uv run python -m pipeline.agy report` gives it in list-price dollars and points of each limit.

- Claude Code writes every prompt to its cache, which costs twice what reading the prompt once does and saves nothing when no two prompts share a beginning. `pipeline.claude_code` turns the cache off.
- A run leaves a fifth of Claude Code's five-hour limit unused, since the account is also worked from, and Antigravity's none.
