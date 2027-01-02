# Sources

What each indexed source holds, what was looked for and isn't there, and the judgments made in reading it. Each source's fetch, scrape and parse scripts in `backend/pipeline/` say where it is saved and how it is read.

## Across sources

- Records of one piece of work are joined into a project when a reader judges them the same work with high confidence (`data/links.jsonl`); `backend/pipeline/link_candidates.py` proposes the pairs, by students' names. A student is matched by any first name they are printed with ("J. Lewis Wallace" is "Lewis Wallace", "Zijian (John) Ma" is "John Ma"), which found pairs a first-and-last-name match missed.
- Every project has a search card, written by a model under its source's brief in `prompts/`. Cards feed search but are never shown, so they mustn't pass for data. A card is rewritten when what it was read from changes, as when a poster joins a grant.
- Hand corrections go in `data/overrides.jsonl`, which patches records as the parsers write them; a record edited by hand is lost on the next parse.
- Presenters' email addresses are never kept: the scrapers drop them from APIs, and posters that print one are redacted. An address inside a poster's image would not be caught.
- The PDFs the site hosts (Expo 2020 and 2022 posters, NURJ papers) are in `data/pdfs/`, out of clones and the deploy image. `backend/pipeline/upload_files.py` uploads what changed to the Cloudflare R2 bucket `prowl-files`, served at `https://files.prowl.nu/`. A file's name there is for people to read, so it changes if the work's title or year is corrected. Until 31 December 2026 they were named by source, as `/nurj/arch-n2-20e2-0k97.pdf` and `/expo/2022/<ForagerOne id>.pdf`. It needs `CLOUDFLARE_ACCOUNT_ID` in `.env`, and a Cloudflare API token with R2 edit and prowl.nu cache purge in `~/.cloudflare_token` (or `CLOUDFLARE_API_TOKEN`).

## SURG winners, 2007-2024

- 2007-2009 are from the Provost's former Undergraduate Research Grants site, 2010-2019 from OUR's earlier sites, all from pinned Wayback captures. 2014's announcement page was never captured, but OUR's news listing showed it in full. No list from 2006 or earlier was ever posted, and the 2025 and 2026 lists aren't published.
- Only 2007-2017 name faculty advisors; for 2018-2024 see `docs/leads.md`. Titles from 2014 and 2018-2022 were cut at about 40 characters on the winners pages, and the cards read them as such.

## Academic-year URGs, 2006-07 to 2014-15

- Wayback only. Linked to the theses they funded, by hand to the starred 2011 Symposium posters of two October 2010 winners, whose post gives no titles, and to SURG grants, posters and each other by the `ay_urg` pairing, matched by title or judged by Gemini 4 Neon under `prompts/judge_ay_urg_candidates.md`. Medium effort's verdicts were kept; the few links it made that high didn't were read by hand.
- A grant and a SURG grant of one project are one project, headed by the SURG grant: an Academic Year URG often carried a summer's project on, or led into one.
- Projects no other card stands for have cards in `data/generated/ay_urg_cards.jsonl`, written under `prompts/ay_urg_card.md`. A travel grant's card is of the work presented and a Language Grant's of the language and place studied, with a `made_title` where no record prints one. The October 2010 winners are skipped, as their post names only students and majors.
- Conference Travel and Language Grants are listed with the URGs and kept with what their list says they were for, which a result shows under the names.
- 2009-10 was never posted: the Provost's awards index stops at 2008-09, and OUR's news starts in September 2010. The Symposium's 2010 URG stars are the only trace.
- 2013-14's winter post was never captured on its own; it is in full in the news listing capture SURG 2014 is read from.
- 2015-16 on, no list exists anywhere public: OUR's site captures, live WordPress pages and media, annual reports (aggregate figures only) and web search turned up nothing, for roughly 100-135 grants a year. Asking OUR is the only complete route. Partial traces: the Academic Year Fletcher Award winners and the AYURG proposals on OUR's [sample grant proposals page](https://undergradresearch.northwestern.edu/advising/sample-grant-proposals/).

## Undergraduate Research Symposium, 2003-2011

- Expo's predecessor, run by the Provost's office until 2010 and by OUR in 2011.
- No 2005 program was posted (its page shows only a photo gallery and the plenary presenters), and the only capture of the 2007 program is truncated and doesn't open.
- 2006 is a draft program in Word, read from a textutil HTML conversion committed beside it.
- 2003's program gives most projects no title. Their listings keep `title: null`, and the site shows the `made_title` their poster cards wrote from the description.
- Left out: creative performances listed without an advisor, mostly ensemble recitals of other composers' music.
- The 2009 program prints one student, Rohan Kumthekar, as their own faculty advisor, and Expo's 2018 program two, Anam Furrukh and Joshua Inwald. Such an advisor is dropped. Kumthekar's grant names Samuel Stupp; the other two's advisors are in no source here.

## Expo programs, 2012-2026

From the [program archive](https://undergradresearch.northwestern.edu/share/expo/undergraduate-research-and-arts-exposition-program-archive/). Every poster that no grant presents has its own card.

## Expo 2020

- Held online on ForagerOne. The printed program guide lists only presenters and titles, so abstracts, majors and posters come from the platform, scraped by id: the event has expired, so its listing endpoints refuse, but each presentation is still served by id. A pinned Wayback capture of the full listing from 2020-05-28 is the only source of the subject tags.
- ForagerOne's mentor field is empty throughout, so advisors come from posters and abstracts that name one by label.
- One poster is gone, 2276's ("Hungry Thirsty Roots"): the platform's storage has lost it and the Wayback Machine never had it. Amy Rogin's project was never posted; her listing takes its abstract from her 2019 AGU Fall Meeting abstract (`data/raw/expo2020_supplements.json`), and results credit it to AGU.
- 2289 is a video from OUR itself, not a student project. 2054 and 2263 are one project, as a talk and as a video.
- 10 of the presentations' YouTube videos were already gone in November 2026; the rest are in `expo2020-videos`.

## Expo 2022

- The 2022 program links online posters on ForagerOne (`nuexpo22`, event 627, under a second Northwestern institution record). The Wayback Machine has none of it; the event was found by matching presenters to the program, and ids 46,000-47,000 scanned in full.
- Each poster is matched to the program listing naming one of its presenters with the closest title and abstract. The listing keeps the program's title, abstract and advisors, and adds the poster's details and text. The form's pronouns are not kept.
- The posters' funding acknowledgments name some SURG and AY URG grants, evidence for pairing grants with posters and for SURG advisors of 2018-2024.
- 2022's low-confidence links were judged again with the poster's text, and the cards whose ForagerOne abstract differs most from the program's were rewritten from it. The other 2022 cards are from the program alone.
- YouTube answers a burst of downloads with a bot check, so `fetch_forager_videos.py` downloads the voiceovers slowly.

## NURJ

- `backend/pipeline/nurj_works.py` merges NURJ's print papers, posts and attached documents into one work each, and leaves out features, letters, interviews, site templates and other schools' CAURS work, listing each with the reason. Most works are only in a print edition.
- Each work's abstract is copied out of its versions by a model, every paragraph checked against its source.
- A byline's later authors are the paper's advisors where it, or another source's record, names them as such; the first author is its student.
- No PDF survives of the papers in Issuu print volumes. `nurj_pdfs.py` draws them again from the archived layer files Issuu's reader used, with the page's own fonts over its background image, so the text stays selectable. Where a font gives letters private use codes, Issuu's own text of the page says what they stand for; about 100 ambiguous characters are left as codes. One page of the 2020-21 volume was never archived and stands as its archived text. Word documents need LibreOffice (`soffice`), and are left out where it isn't installed.
- What NURJ links but hosts elsewhere is saved in `data/raw/nurj_extra/`. Gone, with no capture anywhere: 10 of the 40 YouTube videos (private or deleted), 6 Google Drive files (the four 2019-20 theses whose posts show only a summary, a paper on Mahler's piano quartet, a marketing strategy), and 7 Scribd documents, of which only the embeds' page text survives. Five Issuu volumes' images are missing from the Wayback Machine (each volume's `missing.json`).

## Leopold Fellows, 2008-09 to 2026-27

- Paid undergraduate research assistants on a faculty member's history project, run by the Chabraja Center for Historical Studies. The Library Leopold Fellows (from 2026-27) are library student employees and are left out.
- The lists change after they are posted, so each year is read from every capture that lists it: a fellow a later list dropped is kept, and every value a capture prints otherwise is kept in `extra.variants`.
- A project is the faculty member's. Fellowships are joined into one project by mentor and title, renamed projects judged from the 2008-13 descriptions and the mentors' faculty pages and CVs. A fellow's own grant, poster or thesis is never the same work, even on the same subject, so those are linked only as related.
- A returning fellow's asterisk marks a return to the program, not to the project.
- Cards name the professor and what the project studies, not the fellows. Readers could use what they knew of a professor's books where a title plainly matches one; of four such cards checked against the publisher, one named a case the publisher doesn't, and was cut. Glosses that said what the entries lack, or what else the professor works on, pulled projects toward unrelated searches once embedded, so the brief now forbids them.
- A project is titled as its latest year titles it, since a faculty project is retitled as it grows and the latest title is the one its author now uses.

## Honors theses

- **MMSS** ([library](https://mmss.wcas.northwestern.edu/thesis/), behind a Northwestern login, in the private `mmss-papers`): most of its files are a placeholder page, "This MMSS Thesis Document is Unavailable/Unpublished", for every paper whose copyright is pending or unpublished, almost all from before 2005. Those theses have only the catalog's title, students and year. Where the paper exists, what it prints takes precedence over the catalog, whose titles are often working titles and whose names and years are sometimes wrong. Joint theses, catalogued once per author, are one thesis each. The papers' full text is in `mmss-papers` (`text/`), out of this repository, and the cards are written from it, so search draws on whole papers that the site doesn't show. The site hosted the papers at `files.prowl.nu/mmss/` until 31 December 2026; they are no longer public, and a thesis links its file in the library instead (`AGENTS.md` says where the copies are). Whoever has no Northwestern login sees only a sign-in page there.
- **Economics**: only student and title, no advisor or abstract.
- **Political Science**: 2015-16 lists no theses. The page withholds some abstracts, and prints a few under two theses, where only the one whose title they match keeps them.
- **Computer Science**: honors theses are published as department technical reports, which don't say which are theses; their title pages do, from 2022. No earlier report mentions a bachelor's degree or honors in its first six pages, though the 20 scanned Institute for the Learning Sciences reports (1990-1994) have no text to search. NU-CS-2024-16 names no degree but is Mercedes Sandu's undergraduate thesis, and names no advisor, so `data/overrides.jsonl` gives Ian Horswill. NU-CS-2022-01 (probably a master's thesis) and 2023-06 name no degree and are left out.
- Most theses have no abstract or paper anywhere, and their cards are read from the title. A card names as advisor only someone a listing, a linked record or the paper names as such, or whom the paper thanks for guiding it, not those thanked for comments, data or an idea.
