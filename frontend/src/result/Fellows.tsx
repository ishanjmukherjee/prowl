import { useContext } from 'react'
import { type Fellowship } from '../api/types.ts'
import { academicYear } from '../project.ts'
import { list, nearTitle } from '../text.ts'
import { Quotes, useOpened } from './context.ts'
import { Marked, People } from './Marked.tsx'

// The rows a result shows of a project's fellowships before "Show earlier years".
const FELLOW_ROWS = 3

// Whose a project that Leopold Fellows assisted on is, which is a faculty
// member's and not the fellows', and who they were. It stands where an abstract
// does, in place of a byline: no project has both a fellowship and a record of
// another kind. Fellows of one year are named in the line itself,
// those of several in a row a year under it, newest first, as the title is the
// latest year's. A year whose entry titles or describes the project otherwise
// than the result's title (see nearTitle) says how: a project is retitled as it
// grows, and one year's fellows may work on one part of it. A result shows the
// latest FELLOW_ROWS rows until asked for the rest; a project's own page, and a
// result whose quoted phrase is in a later row, shows all.
export function Fellows({
  fellowships,
  title,
  open,
}: {
  fellowships: Fellowship[]
  title: string | null
  open: boolean
}) {
  const quotes = useContext(Quotes)
  const [all, setAll] = useOpened(`fellows ${fellowships[0].id}`, open)
  const rows: { key: string; when: string; fellows: string[]; as: string | null; on: string | null }[] = []
  const named = (r: Fellowship) => r.title ?? r.description ?? null
  // A year some of whose entries name the project otherwise says what each
  // of its entries names it, also the one that names it as the result does.
  const varied = new Set(fellowships.filter((r) => named(r) !== null && !nearTitle(named(r)!, title)).map((r) => r.year))
  for (const r of [...fellowships].sort((a, b) => b.year - a.year || (a.id < b.id ? -1 : 1))) {
    const name = varied.has(r.year) ? named(r) : null
    let row = rows.find((x) => x.when === academicYear(r) && nearTitle(x.as ?? x.on, name))
    if (!row) {
      row = { key: r.id, when: academicYear(r), fellows: [], as: name && r.title, on: name && !r.title ? name : null }
      rows.push(row)
    }
    row.fellows = [...new Set([...row.fellows, ...r.students])]
  }
  const hidden = rows.slice(FELLOW_ROWS)
  const found =
    quotes !== null &&
    hidden.some((x) => [...x.fellows, x.as ?? '', x.on ?? ''].some((t) => new RegExp(quotes.source, 'iu').test(t)))
  const shown = all || found ? rows : rows.slice(0, FELLOW_ROWS)
  const who = (x: (typeof rows)[number]) => (
    <>
      <People text={list(x.fellows)} />
      {x.as && (
        <>
          , as “<Marked text={x.as} />”
        </>
      )}
      {x.on && (
        <>
          , on <Marked text={x.on} />
        </>
      )}
    </>
  )
  const faculty = list([...new Set(fellowships.flatMap((r) => r.advisors ?? []))])
  const led = <People text={`Faculty project of ${faculty}, with ${new Set(rows.flatMap((x) => x.fellows)).size === 1 ? 'student' : 'students'}`} />
  if (rows.length === 1)
    return (
      <p className="fellows">
        {led} {who(rows[0])}
      </p>
    )
  return (
    <div className="fellows">
      {led}:
      <ul>
        {shown.map((x) => (
          <li key={x.key}>
            <span className="when">{x.when}</span>
            <span>{who(x)}</span>
          </li>
        ))}
      </ul>
      {shown.length < rows.length && (
        <button aria-expanded="false" onClick={() => setAll(true)}>
          Show earlier years
        </button>
      )}
    </div>
  )
}
