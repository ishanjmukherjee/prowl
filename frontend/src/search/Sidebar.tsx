import { type ReactNode, useState } from 'react'
import type { Counts } from '../api/types.ts'
import { DISCIPLINE } from '../disciplines.ts'
import { type Source, SOURCES } from '../project.ts'
import { ByArea, Field, Option } from './options.tsx'
import { type Query } from './query.ts'
import { Years } from './Years.tsx'

const LISTED = 9 // the most disciplines listed beside those chosen, until all are asked for

// What the site is, and the filters, in a column beside the results where the
// window is wide enough for one, each filter with how many projects it would leave (see Counts). It stays
// in view as the results scroll, and scrolls by itself where it is taller than
// the window. Of the disciplines it lists those with the most results, or all
// of them by area, where an area's name chooses or drops all of its own at
// once. children go under the filters and stay in view.
export function Sidebar({
  query: { sources, from, to, disciplines: chosen },
  counts,
  onSource,
  onChange,
  children,
}: {
  query: Query
  counts: Counts | undefined
  onSource: (source: Source) => void
  onChange: (edit: Partial<Query>) => void
  children?: ReactNode
}) {
  const [all, setAll] = useState(false)
  const count = (id: string) => counts?.disciplines[id] ?? 0
  const most = [...DISCIPLINE.keys()].sort((a, b) => count(b) - count(a))
  const filtered = sources.length > 0 || from !== '' || to !== '' || chosen.length > 0
  return (
    <aside className="sidebar" aria-label="Filters">
      <div className="options">
        <p className="tagline">Search Northwestern undergraduate research</p>
        <section role="group" aria-labelledby="filter-type">
          <h2 id="filter-type">Type</h2>
          {SOURCES.map(([source, label]) => (
            <Option
              key={source}
              count={counts?.sources[source]}
              state={sources.includes(source) ? 'all' : 'none'}
              onClick={() => onSource(source)}
            >
              {label}
            </Option>
          ))}
        </section>
        <section>
          <h2>Years</h2>
          <Years from={from} to={to} onChange={onChange} />
        </section>
        <section role="group" aria-labelledby="filter-field">
          <h2 id="filter-field">Field</h2>
          {all ? (
            <ByArea chosen={chosen} counts={counts} onChange={(disciplines) => onChange({ disciplines })} />
          ) : (
            counts &&
            most
              .filter((d, i) => i < LISTED || chosen.includes(d))
              .map((id) => <Field key={id} id={id} chosen={chosen} counts={counts} onChange={(disciplines) => onChange({ disciplines })} />)
          )}
          <button className="act" aria-expanded={all} onClick={() => setAll(!all)}>
            {all ? 'Show fewer' : `All ${DISCIPLINE.size} fields`}
          </button>
        </section>
        {filtered && (
          <button className="act" onClick={() => onChange({ sources: [], from: '', to: '', disciplines: [] })}>
            Clear filters
          </button>
        )}
      </div>
      {children}
    </aside>
  )
}
