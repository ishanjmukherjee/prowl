import { useContext } from 'react'
import { type Source, YEARS } from '../project.ts'
import { Filter } from './context.ts'

// A source tag, as "Expo 2026". It is a link to the search filtered to its
// source and its year alone, or with both dropped if the search is filtered
// to just that already; on the search page a plain click changes the filters
// in place, keeping the query and disciplines, and on a project's page it
// shows that search in place (see ProjectPage). The source is the filter the
// tag's own source falls under: a Symposium tag filters to Expo projects, as
// the source filter groups them, and an AY URG tag filters to grants, as a
// SURG tag does. A Leopold tag stands for all a project's fellowships, from year to
// last: it reads as the academic years they span ("Leopold 2014–27" for
// 2014-15 to 2026-27) and filters to those years.
export function Tag({
  look,
  source,
  year,
  last = year,
  name,
}: {
  look: string
  source: Source | ''
  year: number
  last?: number
  name: string
}) {
  const filter = useContext(Filter)
  const on = source !== '' && (filter?.tagged(source, year, last) ?? false)
  const label = source === 'leopold' ? `${name} ${year}–${String(last + 1).slice(2)}` : `${name} ${year}`
  // The year dropdowns can't show a year outside theirs, so readUrl drops it.
  if (!source || !YEARS.includes(year)) return <span className={`tag ${look}`}>{label}</span>
  return (
    <a
      href={filter ? filter.tagHref(source, year, last) : `/?source=${source}&from=${year}&to=${last}`}
      className={`tag ${look}${on ? ' on' : ''}`}
      title={on ? `Stop filtering by ${label}` : `Filter by ${label}`}
      onClick={(e) => {
        if (!filter || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return
        e.preventDefault()
        filter.tagToggle(source, year, last)
      }}
    >
      {label}
    </a>
  )
}
