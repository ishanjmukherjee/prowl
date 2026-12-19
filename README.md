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

Each of 60 search topics is typed three ways: as keywords, as a question and as a statement of what the searcher wants. Claude and Gemini judged every project in the collection against each topic, and a project counts as relevant only if both call it so. In December 2026, with results ending at an 80% chance of relevance and the weaker matches after them, the fused ranking had a P@10 of 0.58, an nDCG@10 of 0.71, an R@20 of 0.61 and an R@50 of 0.76, averaged over the 55 topics that have relevant projects (15 at the median) and their three phrasings. The 0.8 cutoff kept 39 projects at the median, 38% of them relevant and 76% at least partly so, with 77% of a topic's relevant projects; for the five topics no project answers, it kept 20 at the median. The judges have not been checked against people, so these numbers compare rankings rather than say how good one is; `docs/eval.md` says how the eval was built.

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
