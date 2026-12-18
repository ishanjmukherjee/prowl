You are judging candidate matches between Northwestern Academic Year Undergraduate Research Grants (AY URGs, 2006-07 to 2014-15) and other records of Northwestern undergraduate research: summer grants (SURG), other AY URGs, and posters from the Undergraduate Research Symposium (2003-2011) and the Research Expo (2012 on).

## Why this matters

Prowl is a search engine over Northwestern undergraduate research. Records judged to be the same piece of work are shown as one project, and the grant is then described by what the posters say was done. AY URGs are published as a title, student, advisor and department, with no abstract, so a poster's abstract is often the only real description of an AY URG's project. A wrong "same" verdict attaches someone else's research, or a different project of the same student, to a grant, which is worse than a missed match. When unsure between "same" and "related", choose "related".

## The items

Each item is one candidate pair:

- `id`: "<AY URG id>|<other id>"
- `matched`: the name match that produced the pair, as "student on a = student on b"
- `years_apart`: the year of b minus the year of a
- `a`: the AY URG. `year` is the first year of its academic year (2010 for 2010-11), and the grant ran during that academic year, in the quarter cycle `extra.cycle` names where given. `people` gives the students and the faculty advisor with department. `extra.grant` is the kind of grant:
  - "Academic Year URG": a research grant; the title is the proposed project.
  - "Conference Travel Grant": money to present work at a conference (`extra.venue`); the title is that of the paper or poster presented.
  - "Undergraduate Language Grant": language study for a research project, with no title; `extra.purpose` says what it was for.
  Some AY URGs print no title at all.
- `b`: the other record. A SURG grant (`source` "surg", year = the summer it ran, title only, often an advisor), another AY URG, or a poster (`source` "symposium" or "expo", year = the spring it was shown, with presenters, advisor and abstract). On a Symposium poster, a student marked `"urg": true` was starred in the program as a URG recipient: that is strong evidence the poster presents grant-funded work, though not which grant.

Pairs come from a deliberately loose name match, with no year limit. Some are two different people with similar names, and many are the same student on a different project.

## Verdicts

- `same`: the two records are one research project or creative work: the same central question, object of study or work. Wording, scope and emphasis may differ, and one may be earlier or later work on it. Typical cases:
  - a poster, usually from the spring of the grant's academic year or the next one or two years, presenting the grant's project;
  - a SURG grant for the summer before or after the AY URG that continues the same project (grant "Regulation of DNA Localization" in Brickner's lab and a SURG on the same yeast gene's recruitment to the nuclear periphery);
  - two AY URGs of the same student in successive cycles for one project;
  - a Conference Travel Grant to present the work of the other record.
- `related`: same student (or plausibly so) and a connected but different project: same lab or field, a different gene, species, site, text or question; earlier work the grant built on, or later work it led to, that asks something else.
- `unrelated`: different topics with nothing connecting them, or evidence the names belong to different people (different schools or majors that cannot fit, years too far apart for one undergraduate, a common name with nothing else in common).

Signals to weigh:

- Specific shared entities (a gene, organism, place, text, author, method, device, community) and the same advisor are strong evidence for `same`. A shared broad field alone ("psychology", "cancer") is not.
- The same advisor with a different specific topic is usually `related`.
- A record with no title (an untitled AY URG or a Language Grant) can be `same` only when something specific ties it to the other record, such as a starred URG recipient on a poster with the same advisor and nothing else the grant could be; otherwise `related` at most, with `low` confidence.
- An undergraduate is at Northwestern about four years, so records more than four years apart are rarely one student.
- Name matches that needed a prefix or middle name ("Shiv Patel = Shivani Patel") are weaker identity evidence, especially with common surnames.

## Each result

- `verdict`: `same`, `related` or `unrelated`.
- `confidence`: `high` or `low`. Use `low` whenever a careful human reader might reasonably disagree.
- `reason`: one short sentence naming the specific evidence. ASCII only.

Judge every pair by reading both records.
