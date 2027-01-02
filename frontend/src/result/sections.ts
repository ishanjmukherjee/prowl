import { type Listing, type Paper, type Presentation, type ProjectRecord, type Thesis } from '../api/types.ts'
import { academicYear, department, type Grant, SOURCE_NAMES } from '../project.ts'
import { list, sameSet } from '../text.ts'

// A poster's listing, with its poster's year, source and record.
type ExpoEntry = Listing & { year: number; source: Presentation['source']; record: string }

// One stage of a project as its card shows it: a poster's listings that
// share an abstract, a thesis, a paper or a grant, with its students (each
// with their advisors) and its abstract.
export type Student = { name: string; advisors: string[] }
export type Section = {
  key: string
  year: number
  source: string
  title: string | null
  students: Student[]
  abstract: string // '' where a thesis or paper has none
  abstractSource: ExpoEntry['abstract_source']
  label?: string // the stage it was, as its heading names it ("Presented at Expo 2023")
  entries?: ExpoEntry[] // a poster's listings
  records?: Exclude<ProjectRecord, Presentation>[] // a thesis's records, or a paper's, grant's or fellowship's one
}

// A grant as a stage of its project: "Funded by SURG 2022", or for an
// academic-year grant its kind and year, "Funded by a Conference Travel
// Grant, 2019–20".
export function fundedBy(g: Grant) {
  if (g.source !== 'ay_urg') return `Funded by ${SOURCE_NAMES[g.source]} ${g.year}`
  return `Funded by ${/^[AEIOU]/.test(g.grant) ? 'an' : 'a'} ${g.grant}, ${academicYear(g)}`
}

// A project's theses and papers as sections: a thesis two departments list
// (or one library catalogues twice) is one thesis, shown once with every
// department that lists it and the first abstract any listing gives.
export function writings(theses: Thesis[], papers: Paper[]): Section[] {
  const people = (r: Thesis | Paper) => r.students.map((name) => ({ name, advisors: r.advisors }))
  const out: Section[] = []
  if (theses.length) {
    const t = theses[0]
    const students: Student[] = []
    for (const r of theses)
      for (const x of people(r)) {
        const student = students.find((y) => y.name === x.name)
        if (student) student.advisors = [...new Set([...student.advisors, ...x.advisors])]
        else students.push(x)
      }
    const departments = [...new Set(theses.map(department))]
    out.push({
      key: t.id,
      year: t.year,
      source: t.source,
      title: t.title,
      students,
      abstract: theses.find((r) => r.abstract)?.abstract ?? '',
      abstractSource: null,
      label: `${list(departments)} thesis ${t.year}`,
      records: theses,
    })
  }
  for (const x of papers)
    out.push({
      key: x.id,
      year: x.year,
      source: x.source,
      title: x.title,
      students: people(x),
      abstract: x.abstract ?? '',
      abstractSource: null,
      label: `Published in NURJ ${x.year}`,
      records: [x],
    })
  return out
}

// Every listing of a project's posters, each with its poster's year, source
// and record, in the order of their ids.
export function expoEntries(records: ProjectRecord[]): ExpoEntry[] {
  return records
    .flatMap((r) => (r.kind === 'presentation' ? r.listings.map((e) => ({ ...e, year: r.year, source: r.source, record: r.id })) : []))
    .sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
}

// A poster presented by several students is listed once per presenter, usually
// with the same abstract; show each abstract once, with everyone who presented
// it. The API gives versions of one abstract one text (see the backend's
// projects.fold), so the same text is the same abstract. Advisors stay with
// the students whose listing names them.
export function sections(expo: ExpoEntry[]): Section[] {
  const byAbstract = new Map<string, Section>()
  for (const e of expo) {
    let s = byAbstract.get(e.abstract)
    if (!s) {
      s = {
        key: e.id,
        year: e.year,
        source: e.source,
        title: e.title,
        students: [],
        abstract: e.abstract,
        abstractSource: e.abstract_source,
        label: `Presented at ${SOURCE_NAMES[e.source]} ${e.year}`,
        entries: [],
      }
      byAbstract.set(e.abstract, s)
    }
    s.entries!.push(e)
    const advisors = e.advisors
    for (const name of e.presenters) {
      const student = s.students.find((x) => x.name === name)
      if (student) student.advisors = [...new Set([...student.advisors, ...advisors])]
      else s.students.push({ name, advisors })
    }
  }
  return [...byAbstract.values()]
}

// "X and Y, advised by A" when every student has the same advisors; otherwise
// each student's advisors in parentheses after their name, students with
// advisors first so that a trailing parenthesis never reads as the team's.
export function byline(students: Student[]) {
  return credited(students.map((x) => ({ name: x.name, more: x.advisors, also: false })))
}

// A student as one line names them: with the advisors it gives them, and
// whether those are besides others already given.
type Credit = { name: string; more: string[]; also: boolean }

const advised = (x: Credit) => (x.more.length ? `${x.also ? 'also ' : ''}advised by ${list(x.more)}` : '')
const alike = (xs: Credit[]) => xs.every((x) => sameSet(x.more, xs[0].more) && (!x.more.length || x.also === xs[0].also))

function credited(xs: Credit[]) {
  if (!xs.length) return ''
  if (alike(xs)) return [list(xs.map((x) => x.name)), advised(xs[0])].filter(Boolean).join(', ')
  const ordered = [...xs.filter((x) => x.more.length), ...xs.filter((x) => !x.more.length)]
  return list(ordered.map((x) => (x.more.length ? `${x.name} (${advised(x)})` : x.name)))
}

// Who did a project, said once: the card's byline names the people given with
// the advisors they had at every stage that names any, and each stage then
// says only what it adds to that (see added). Where one of several students
// had different advisors at different stages, the byline gives only those
// that all of them had throughout.
export function bylined(names: string[], stages: Student[][]): Student[] {
  const found = new Map(
    names.map((name) => [name, stages.flatMap((s) => s.filter((x) => x.name === name && x.advisors.length).map((x) => x.advisors))]),
  )
  const common = (lists: string[][]) => (lists[0] ?? []).filter((a) => lists.every((l) => l.includes(a)))
  const steady = [...found.values()].every((lists) => lists.every((l) => sameSet(l, lists[0])))
  const all = common([...found.values()].flat())
  return names.map((name) => {
    const lists = found.get(name)!
    return { name, advisors: steady ? common(lists) : lists.length ? all : [] }
  })
}

// What a stage's people add to the byline, or null: advisors it doesn't give
// ("Also advised by B", or "Advised by B" where it gives none), students it
// doesn't name ("With Z"), or, where only some of its students took part,
// which ("X, also advised by B").
export function added(students: Student[], top: Student[]): string | null {
  const given = new Map(top.map((x) => [x.name, x.advisors]))
  const whole = top.every((x) => students.some((y) => y.name === x.name))
  const shared = top.every((x) => sameSet(x.advisors, top[0].advisors)) ? (top[0]?.advisors ?? []) : []
  const credits = students.map(({ name, advisors }): Credit => {
    // Someone the byline doesn't name has its advisors only if the stage says so.
    const has = given.get(name) ?? (sameSet(advisors, shared) || (whole && shared.every((a) => advisors.includes(a))) ? shared : [])
    return { name, more: advisors.filter((a) => !has.includes(a)), also: has.length > 0 }
  })
  const joined = credits.filter((x) => !given.has(x.name))
  const rest = credits.filter((x) => given.has(x.name))
  let text: string
  if (whole && alike(credits))
    text = [joined.length && `With ${list(joined.map((x) => x.name))}`, credits.length && advised(credits[0])].filter(Boolean).join(', ')
  else if (whole && rest.every((x) => !x.more.length)) text = `With ${credited(joined)}`
  else text = credited(credits)
  return text ? text[0].toUpperCase() + text.slice(1) : null
}
