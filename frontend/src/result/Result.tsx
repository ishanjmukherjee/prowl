import { useContext, useMemo } from 'react'
import { changed } from '../api/request.ts'
import { type Fellowship, type Project } from '../api/types.ts'
import { DISCIPLINE } from '../disciplines.ts'
import { academicYear, SOURCE_NAMES, untitled } from '../project.ts'
import { type Place, report } from '../telemetry.ts'
import { list, namePattern, nearTitle, sameAbstract, sameSet, sameTitle } from '../text.ts'
import { Abstract } from './Abstract.tsx'
import { Filter, OpenProject, PrintedNames } from './context.ts'
import { Fellows } from './Fellows.tsx'
import { Links } from './Links.tsx'
import { Marked, People } from './Marked.tsx'
import { byline, expoEntries, fundedBy, type Section, sections, type Student, writings } from './sections.ts'
import { ShareButton } from './ShareButton.tsx'
import { paperLink, PDF_NAMES, type SourceLink, sourceLink, thesisLink, winnersLink } from './sourceLinks.ts'
import { Tag } from './Tag.tsx'

// A project as a result: on the search page, with the names printed on it
// that the query names a person by.
export function Result({
  project,
  named = [],
  place: where,
  open = false,
}: {
  project: Project
  named?: string[]
  place: Omit<Place, 'project'>
  open?: boolean
}) {
  const place = { project: project.id, ...where }
  const filter = useContext(Filter)
  const openProject = useContext(OpenProject)
  const filedUnder = project.disciplines.filter((d) => DISCIPLINE.has(d))
  // A click on any of the result's links, also one that opens it in a new
  // tab (a middle click is an auxclick).
  function clicked(e: React.MouseEvent) {
    const a = (e.target as Element).closest<HTMLElement>('a[data-link]')
    if (a && (e.type === 'click' || e.button === 1)) {
      report('click', place, { link: a.dataset.link, record: a.dataset.record })
    }
  }
  const printed = useMemo(
    () => ({
      pattern: namePattern(
        project.records.flatMap((r) =>
          r.kind === 'presentation'
            ? r.listings.flatMap((e) => [...e.presenters, ...e.advisors])
            : [...r.students, ...r.advisors],
        ),
      ),
      named: new Set(named),
    }),
    [project, named],
  )
  const grants = project.records.filter((r) => r.kind === 'grant')
  const theses = project.records.filter((r) => r.kind === 'thesis')
  const papers = project.records.filter((r) => r.kind === 'paper')
  const fellowships = project.records.filter((r) => r.kind === 'fellowship')
  const expo = expoEntries(project.records)
  const parts = sections(expo)
  const written = writings(theses, papers)

  // The byline under the title: the awardees; for a project without a grant,
  // everyone who presented it; or for a thesis or paper alone, its authors.
  // Each person's advisors are named with them when every listing they
  // presented names the same ones.
  const names = grants.length
    ? [...new Set(grants.flatMap((g) => g.students ?? []))]
    : parts.length
      ? [...new Set(parts.flatMap((s) => s.students.map((x) => x.name)))]
      : [...new Set(written.flatMap((w) => w.students.map((x) => x.name)))]
  const pool = parts.length ? parts : written
  const lifted = new Map<string, string[] | null>() // null: advisors vary across their listings
  for (const name of names) {
    const lists = pool.flatMap((s) => s.students.filter((x) => x.name === name).map((x) => x.advisors))
    // Someone no listing names, as the awardee of a grant without posters,
    // has the advisors the grant names.
    if (!lists.length) {
      lifted.set(name, grants.find((g) => g.students?.includes(name))?.advisors ?? [])
      continue
    }
    lifted.set(name, lists.every((l) => sameSet(l, lists[0] ?? [])) ? (lists[0] ?? []) : null)
  }
  const top = names.map((name) => ({ name, advisors: lifted.get(name) ?? [] }))
  const topShared = top.every((x) => sameSet(x.advisors, top[0]?.advisors ?? [])) ? (top[0]?.advisors ?? []) : null
  // A faculty member's project that Leopold Fellows assisted on is theirs,
  // not the fellows': it is named as such, and the fellows follow year by year.
  const faculty = [...new Set(fellowships.flatMap((r) => r.advisors ?? []))]
  const facultyLine = `Faculty project of ${list(faculty)}, assisted by Leopold Fellows`
  // What the faculty wrote in offering the project, each text once.
  const offered: { section: Section; fellowship: Fellowship }[] = []
  for (const r of fellowships) {
    const abstract = r.abstract
    if (abstract && !offered.some(({ section }) => sameAbstract(section.abstract, abstract)))
      offered.push({
        section: { key: r.id, year: r.year, source: r.source, title: null, students: [], abstract, abstractSource: null, records: [r] },
        fellowship: r,
      })
  }
  // The pages listing the fellows: the current year's, and the earlier years'.
  const lists = [...new Map(fellowships.map((r) => [r.url, r])).values()].map((r) =>
    sourceLink(r.id, r.source, r.url, r.url.includes('previous') ? 'Previous Leopold Fellows' : `Leopold Fellows ${academicYear(r)}`),
  )
  // The stages the project went through: a grant, a year's posters at one
  // event, a thesis (however many departments list it) or a paper. With more
  // than one, each stage is a section headed by what it was, newest first,
  // under the title the work was last known by (the backend's
  // projects.last_title), and a grant is one of them.
  const stages = new Set(
    project.records.map((r) => (r.kind === 'grant' || r.kind === 'paper' ? r.id : `${r.kind} ${r.source} ${r.year}`)),
  )
  const staged = stages.size > 1
  const funded: Section[] = staged
    ? grants.map((g) => ({
        key: g.id,
        year: g.year,
        source: g.source,
        title: g.title,
        students: (g.students ?? []).map((name) => ({ name, advisors: g.advisors ?? [] })),
        abstract: '',
        abstractSource: null,
        label: fundedBy(g),
        records: [g],
      }))
    : []
  // A section's place among the project's records, which come earliest first.
  const at = new Map(project.records.map((r, i) => [r.id, i]))
  const latest = (s: Section) =>
    Math.max(...[...(s.entries ?? []).map((e) => e.record), ...(s.records ?? []).map((r) => r.id)].map((id) => at.get(id)!))
  // An abstract is shown once, under the newest stage that gives it: an Expo
  // poster often prints its thesis's, or most of it, and a NURJ paper its poster's.
  const said: string[] = []
  const ordered = [...parts, ...written, ...funded]
    .sort((a, b) => latest(b) - latest(a))
    .map((s) => {
      if (!s.abstract) return s
      if (said.some((t) => sameAbstract(t, s.abstract))) return { ...s, abstract: '', abstractSource: null }
      said.push(s.abstract)
      return s
    })
  // Every listing gets its own link, also where its abstract is shown merged
  // with another's; a year's listings are told apart by their pages.
  const listed = new Map<number, number>()
  for (const e of expo) listed.set(e.year, (listed.get(e.year) ?? 0) + 1)

  // The links to a section's sources: each listing's page in its program, a
  // thesis's paper, report or list, a paper's PDF and post. Brief, they don't
  // name the section's source and year (see below for when). A thesis the
  // MMSS library catalogues twice links the library once.
  function sources(s: Section, brief: boolean): SourceLink[] {
    const label = (name: string, what: string, own = true) =>
      brief && own ? what[0].toUpperCase() + what.slice(1) : `${name} ${what}`
    const links = [
      // Each listing's poster, where Prowl hosts it, then its program page.
      ...(s.entries ?? []).flatMap((e) => {
        const what = `listing${listed.get(e.year)! > 1 && e.page ? `, p. ${e.page}` : ''}`
        const own = e.source === s.source && e.year === s.year
        const name = `${SOURCE_NAMES[e.source]} ${e.year}`
        return [
          ...(e.pdf ? [sourceLink(e.id, 'expo-pdf', e.pdf.url, label(name, PDF_NAMES[e.pdf.kind], own), true)] : []),
          sourceLink(e.id, e.source, e.url, label(name, what, own), true),
        ]
      }),
      // A record's PDF that Prowl hosts comes first, then where it is from.
      ...(s.records ?? []).flatMap((r) =>
        r.kind === 'thesis' && r.pdf
          ? [sourceLink(r.id, 'thesis-pdf', r.pdf, brief ? 'Thesis' : `Thesis ${r.year}`, true)]
          : r.kind === 'paper' && r.pdf
            ? [sourceLink(r.id, 'nurj-pdf', r.pdf, label(`NURJ ${r.year}`, 'paper'), true)]
            : [],
      ),
      // A fellowship's links are the lists of fellows and the faculty's
      // offer, which the card gives apart.
      ...(s.records ?? []).flatMap((r) =>
        r.kind === 'grant'
          ? [winnersLink(r)]
          : r.kind === 'thesis'
            ? [thesisLink(r)]
            : r.kind === 'paper'
              ? [sourceLink(r.id, r.source, r.url, label(`NURJ ${r.year}`, paperLink(r)))]
              : [],
      ),
    ]
    return links.filter((l, i) => links.findIndex((m) => m.href === l.href && m.label === l.label) === i)
  }
  // Where a section's abstract is from, when not from its own source.
  const credit = (s: Section) =>
    s.abstractSource ? [sourceLink(s.key, 'abstract', s.abstractSource.url, `Abstract: ${s.abstractSource.name}`)] : []

  // A section names its students only when they differ from the byline
  // above, and their advisors only when those differ from it too.
  function people(students: Student[]) {
    const own =
      !sameSet(
        students.map((x) => x.name),
        names,
      ) ||
      students.some(
        (x) => lifted.get(x.name) === null || (x.advisors.length > 0 && !sameSet(x.advisors, lifted.get(x.name)!)),
      )
    const repeat = topShared !== null && students.every((x) => sameSet(x.advisors, topShared))
    return own ? byline(repeat ? students.map((x) => ({ ...x, advisors: [] })) : students) : null
  }

  // The sections the card shows under its title. Each is headed by its stage
  // when the project went through several, and by its own title where that
  // differs from the card's, as the work was known then. A thesis or paper
  // with nothing of its own to show, neither title, people nor abstract, has none.
  const all = ordered.map((s) => {
    const own = sameTitle(s.title, project.title) || nearTitle(s.title, project.title) ? null : s.title ? `as “${s.title}”` : 'untitled'
    return {
      section: s,
      heading: own ? `${s.label}, ${own}` : staged ? s.label! : null,
      who: people(s.students),
    }
  })
  const shown = all.filter((x) => x.section.entries || x.heading || x.who || x.section.abstract)
  // With several sections, each one's links sit under it. A thesis or paper
  // not shown has none, so its links come after the last section. With one
  // section or none, all the links do, and a grant's winners list first.
  //
  // A link to a record's own document names the record's source and year
  // ("NURJ 2015 post", "Thesis 2015") unless it sits under a section heading
  // that names them, where it reads "Post", "Thesis". A link to a page
  // listing many records, a grant's winners or a thesis's list, always names
  // it ("SURG 2015 winners").
  const apart = shown.length > 1
  const rest = all.filter((x) => !apart || !shown.includes(x)).map((x) => x.section)
  const winners = staged ? [] : grants.map(winnersLink)
  const below = [...winners, ...rest.flatMap((s) => sources(s, false)), ...rest.flatMap(credit), ...lists]

  // One tag a stage, but one a year for a thesis two departments list (the
  // source links name the department), and one for all a project's
  // fellowships, which can run to fifteen years: the academic years they span.
  const tags: React.ReactElement[] = []
  const tagged = new Set<string>()
  for (const r of project.records) {
    const key = r.kind === 'fellowship' ? 'leopold' : r.kind === 'grant' || r.kind === 'paper' ? r.id : `${r.kind} ${r.source} ${r.year}`
    if (tagged.has(key)) continue
    tagged.add(key)
    if (r.kind === 'grant') tags.push(<Tag key={key} look="surg" source="grants" year={r.year} name={SOURCE_NAMES[r.source]} />)
    else if (r.kind === 'presentation')
      tags.push(<Tag key={key} look="expo" source="expo" year={r.year} name={SOURCE_NAMES[r.source]} />)
    else if (r.kind === 'thesis') tags.push(<Tag key={key} look="thesis" source="theses" year={r.year} name="Thesis" />)
    else if (r.kind === 'paper') tags.push(<Tag key={key} look="nurj" source="nurj" year={r.year} name="NURJ" />)
    else
      tags.push(
        <Tag key={key} look="leopold" source="leopold" year={fellowships[0].year} last={fellowships.at(-1)!.year} name="Leopold" />,
      )
  }

  return (
    <PrintedNames.Provider value={printed}>
      <article className="result" onClick={clicked} onAuxClick={clicked}>
        <ShareButton project={project} place={place} />
        <div className="tags">
          {/* A tag for each stage, in the order the project went through
              them, an arrow before each but the first. */}
          {tags.map((tag, i) =>
            i ? (
              <span key={tag.key} className="then">
                <span aria-hidden="true">→</span>
                {tag}
              </span>
            ) : (
              tag
            ),
          )}
          {/* The disciplines the project is filed under. Each is a link to
              the search with it chosen, or dropped if it is chosen already;
              on the search page a plain click changes the filter in place. */}
          {filedUnder.length > 0 && (
            <span className="filed">
              {filedUnder.map((d) => {
                const { label } = DISCIPLINE.get(d)!
                const on = filter?.chosen.includes(d) ?? false
                return (
                  <span key={d}>
                    <a
                      href={filter ? filter.href(d) : `/?discipline=${d}`}
                      className={on ? 'on' : undefined}
                      title={on ? `Stop filtering by ${label}` : `Filter by ${label}`}
                      onClick={(e) => {
                        if (!filter || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return
                        e.preventDefault()
                        filter.toggle(d)
                      }}
                    >
                      {label}
                    </a>
                  </span>
                )
              })}
            </span>
          )}
        </div>
        <h2>
          <a
            href={`/p/${project.share}`}
            data-link="page"
            onClick={(e) => {
              // On the project's own page, the link is to that.
              if (!openProject || changed || where.on === 'project') return
              if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return
              e.preventDefault()
              openProject(project)
            }}
          >
            {project.title ? <Marked text={project.title} /> : <span className="untitled">{untitled(project)}</span>}
          </a>
        </h2>
        <p className="people">
          <People text={top.length ? byline(top) : facultyLine} />
        </p>
        {/* What a travel or language grant was for, as its list says. */}
        {grants.map(
          (g) =>
            g.source === 'ay_urg' &&
            g.note && (
              <p key={g.id} className="grant-note">
                {g.grant}, {academicYear(g)}: {g.note[0].toUpperCase() + g.note.slice(1)}
              </p>
            ),
        )}
        {shown.map(({ section, heading, who }) => (
          <Abstract
            key={section.key}
            section={section}
            heading={heading}
            people={who}
            links={apart ? [...sources(section, heading !== null), ...credit(section)] : []}
            place={place}
            open={open}
          />
        ))}
        {fellowships.length > 0 && (
          <Fellows fellowships={fellowships} title={project.title} heading={top.length ? facultyLine : null} open={open} />
        )}
        {offered.map(({ section, fellowship }) => (
          <Abstract
            key={section.key}
            section={section}
            heading={`Faculty-provided project description, ${academicYear(fellowship)}`}
            people={null}
            links={
              fellowship.offered
                ? [
                    sourceLink(
                      section.key,
                      'leopold-offered',
                      fellowship.offered,
                      `Faculty projects ${academicYear(fellowship)} (archived)`,
                    ),
                  ]
                : []
            }
            place={place}
            open={open}
          />
        ))}
        <Links links={below} />
      </article>
    </PrintedNames.Provider>
  )
}
