# Prowl

Search engine for Northwestern undergraduate research, live at [prowl.nu](https://prowl.nu): [SURG](https://undergradresearch.northwestern.edu/funding/surg/) and Academic Year URG grants, [Expo](https://undergradresearch.northwestern.edu/share/expo/) and Symposium posters, honors theses, NURJ papers and Leopold fellowships, from 1980 to 2026. Search by topic, method, field or person, and filter by source, years and discipline.

<img src="docs/screenshot.png" width="560" alt="Prowl's results for &quot;how to build a moon colony&quot;: two results, a 2024 SURG grant on metals for lunar inflatables and a 2020 Expo poster on team performance in long-duration space exploration, then an offer to show the weaker matches">

## Try it

A few of the examples the search box cycles through, with their first results:

- **how to build a moon colony**: "Metal Selection and Characterization for Lunar Inflatables" (SURG 2024) and "Team Performance in Long-Duration Space Exploration" (Expo 2020), the only two results.
- **creative writing project for classics majors**: "The Chronicles of Dido: A Mythical Retelling" (SURG 2024), "'The Bruise,' a Poetry Manuscript Retelling Ovid's Metamorphoses" (Symposium 2003).
- **research interviewing doctors**, a method rather than a topic: "Inecesáreas: Understanding the Prevalence of Medically Unnecessary Cesareans in Buenos Aires, Argentina" (SURG 2014, Expo 2015).
- **music research using old recordings**: second, "Gustav Mahler's Piano Rolls: Implications for Performance Practice and Piano Transcription" (SURG 2023), whose record never says "recording".

Results end where a project stops being likely to be relevant, so a narrow search gets a handful and "biology" nearly a thousand. The JSON API is open, with no key, and `frontend/public/llms.txt` lists its parameters:

```sh
curl -s 'https://prowl.nu/api/search?q=how+to+build+a+moon+colony' \
  | jq -r '.results[] | "\(.title)  [\([.records[] | "\(.source) \(.year)"] | join(", "))]"'
```

## How well it ranks

60 search topics, each typed as keywords, as a question and as a statement of what the searcher wants, with every project in the collection judged for each by two model families, Claude and Gemini. A project counts as relevant only if both call it so. In December 2026, averaged over the 55 topics that have relevant projects (15 at the median) and over each topic's three phrasings:

| Ranking | P@10 | nDCG@10 | R@20 | R@50 |
| --- | --- | --- | --- | --- |
| Prowl: BM25 and dense, fused | 0.58 | 0.71 | 0.60 | 0.75 |
| BM25 alone | 0.49 | 0.59 | 0.52 | 0.65 |
| Dense alone | 0.59 | 0.72 | 0.61 | 0.77 |

- The fused ranking beats BM25 alone on nDCG@10 for 53 of the 55 topics (p < 0.001, paired randomization test over topics). Dense retrieval alone scores level with it: no measure differs at p < 0.05.
- Questions are the hardest phrasing: P@10 is 0.50 for them and 0.62 for keywords.
- Of 61 hand-written searches for one particular project, 58 find it first and all 61 in the top 10.
- The judges have not been checked against people, so the scores compare rankings rather than say how good any of them is.

`docs/eval.md` says how the eval was built. From `backend/`, `uv run python -m eval_rank run [--ranker bm25|dense]` reproduces the table and `uv run python -m eval_topics items` the known-item searches.

## How search works

Each piece of work is one record, read from the sources' own pages, programs and PDFs: title, people, advisors, abstract and links back to the source. A result shows only those, with links to check them.

Ranking fuses two searches:

- BM25 over the records' text.
- Dense retrieval over embeddings made with Voyage AI (`voyage-4-large` for the index; `voyage-4-nano`, run on the server, for queries).

A language model wrote a search card for each project, holding the fields, concepts and searches that would find it, plus the acronyms it uses. The cards feed both searches but are never shown. The disciplines each project is filed under were also read off its records by a language model.

## Layout

- `backend/`: the FastAPI app (`app.py`, `search.py`) and the data pipeline (`pipeline/`), which fetches, parses, links, cards and embeds the sources.
- `frontend/`: the React and Vite app.
- `data/`: raw sources (`raw/`), parsed records (`records/`), generated cards and filings (`generated/`) and the search index (`index/`).
- `prompts/`: the briefs the cards, filings and link judgements were written under.

## Running it locally

```sh
git clone https://github.com/ishanjmukherjee/prowl
cd prowl/backend && uv sync && uv run uvicorn app:app --port 8000
cd prowl/frontend && npm ci && npm run dev   # proxies /api to port 8000
```

A clone downloads about 400 MB, most of it the search index. The raw sources (about 2.4 GB) and the PDFs the site hosts stay in Git LFS and are left out of clones; `.lfsconfig` says how to fetch them.

The query log and feedback form need `DATABASE_URL`. Search works without it.

## Deployment

Pushes to `main` deploy to Railway from the `Dockerfile`.

## More

`AGENTS.md` is the guide for working on the code. `docs/` holds the detail of each source, of search and of the frontend, and `ROADMAP.md` what is planned.
