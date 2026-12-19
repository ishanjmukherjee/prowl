# Prowl

Search engine for Northwestern undergraduate research, live at [prowl.nu](https://prowl.nu): [SURG](https://undergradresearch.northwestern.edu/funding/surg/) and Academic Year URG grants, [Expo](https://undergradresearch.northwestern.edu/share/expo/) and Symposium posters, honors theses, NURJ papers and Leopold fellowships, from 1980 to 2026. Search by topic, method, field or person, and filter by source, years and discipline.

## Try it

![Prowl's first two results for "creative writing project for classics majors": a SURG grant for a retelling of Dido and a Symposium poetry manuscript retelling Ovid](docs/example-classics.png)

![Prowl's first two results for "research interviewing doctors": projects on unnecessary cesareans in Buenos Aires and on how journalists and health care workers in South Africa see HIV/AIDS](docs/example-doctors.png)

The JSON API is open, with no key, and [prowl.nu/llms.txt](https://prowl.nu/llms.txt) lists its parameters. A search for natural experiments among economics and political science theses since 2015:

```sh
curl 'https://prowl.nu/api/search?q=natural+experiment&source=theses&from=2015&to=2026&discipline=economics&discipline=political-science'
```

```jsonc
{
  "results": [
    {
      "id": "econ-2020-013",
      "share": 78733450,
      "title": "Congressional Representation and Federal Funding — Evidence from Unexpected Departures of US House Members",
      "made_title": null,
      "disciplines": ["economics", "political-science"],
      "records": [
        {
          "id": "econ-2020-013",
          "source": "theses",
          "kind": "thesis",
          "year": 2020,
          "title": "Congressional Representation and Federal Funding — Evidence from Unexpected Departures of US House Members",
          "url": "https://economics.northwestern.edu/undergraduate/major/undergraduate-economics-honors-senior-theses.html",
          "students": ["Tim Zhang"],
          "advisors": [],
          "abstract": null,
          "pdf": null,
          "department": "Economics",
          "academic_year": "2019-2020",
          "report": null
        }
      ],
      "named": []
    }
    // and six more, on immigrants' schooling after disasters at home, home advantage in football's Covid lockdown matches, ...
  ],
  "total": 7,
  "weaker": 500,
  "disciplines": ["economics", "education", "political-science", "business-finance", "gender-sexuality", "psychology", "earth-environment"],
  "empty": [/* the 30 disciplines no result is filed under */],
  "filed": {"of": 2, "all": 1, "any": 6}
}
```

The one thesis filed under both disciplines comes first, then the six filed under one of them. `weaker` counts the further projects the search ranked but judged unlikely to be relevant, which `all=1` adds after the results.

## How well it ranks

Each of 60 search topics is typed three ways: as keywords, as a question and as a statement of what the searcher wants. Claude and Gemini judged every project in the collection against each topic, and a project counts as relevant only if both call it so. In December 2026, with results ending at an 80% chance of relevance and the weaker matches after them, the fused ranking scored, averaged over the 55 topics that have relevant projects (15 at the median) and their three phrasings:

- P@10, the share of the first ten results that are relevant: 0.58
- nDCG@10, which also weighs how relevant each is and how high it stands: 0.71
- R@20, the share of a topic's relevant projects in the first 20: 0.61
- R@50, the same in the first 50: 0.76

`docs/eval.md` says how the eval was built.

## How search works

Each piece of work is one record, read from the sources' own pages, programs and PDFs: title, people, advisors, abstract and links back to the source. A result shows only those, with links to check them.

Ranking fuses two searches:

- BM25 over the records' text.
- Dense retrieval over embeddings made with Voyage AI (`voyage-4-large` for the index; `voyage-4-nano`, run on the server, for queries).

A language model wrote a search card for each project, holding the fields, concepts and searches that would find it, plus the acronyms it uses. The cards feed both searches but are never shown. The searches are document expansion by query prediction, as in [doc2query](https://arxiv.org/abs/1904.08375) (Nogueira et al., 2019), written by a prompted model in place of a trained one: BM25 indexes them with the project's text, and the dense side embeds each on its own, so a query can match a search the project would answer as well as the project itself. The disciplines each project is filed under were also read off its records by a language model.

### Where results end

Dense retrieval scores every project for every query, so a ranking alone doesn't say where a query's answers stop. A logistic model gives each project a chance of being relevant to the query, from three things search already computes:

- its dense score;
- how far that falls below the best project's for the same query, which lets one threshold serve both narrow and broad queries;
- the share of the query's words it holds, each weighted by IDF, so that "study" counts for little.

The weights were fitted by logistic regression to Claude Sonnet's judgments of whether a result is at least a fair answer. It judged a stratified sample of each query's ranking (every project in the first 30, then fewer the further down) for topic, field-name, known-item, person and query-log searches, and for searches with no good answer, such as gibberish. Projects at least 80% likely to be relevant are the results, and the rest follow as weaker matches. The 0.8 was chosen on the ranking eval's topics (above), as where F2, which counts recall twice as much as precision, levels off. `docs/search.md` ("Where results end") has what was tried and dropped, and `backend/eval_cutoff.py` the fitting.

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
