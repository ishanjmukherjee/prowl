import { type ReactNode, useState } from 'react'
import type { Counts } from '../api/types.ts'
import { AREAS, DISCIPLINE, MEMBERS } from '../disciplines.ts'
import { Tagline } from '../layout.tsx'
import { type Source, SOURCES } from '../project.ts'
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
  const drop = (ids: string[]) => onChange({ disciplines: chosen.filter((d) => !ids.includes(d)) })
  const add = (ids: string[]) => onChange({ disciplines: [...chosen, ...ids.filter((d) => !chosen.includes(d))] })
  const discipline = (id: string) => {
    const on = chosen.includes(id)
    return (
      <Option key={id} count={counts?.disciplines[id]} state={on ? 'all' : 'none'} onClick={() => (on ? drop([id]) : add([id]))}>
        {DISCIPLINE.get(id)!.label}
      </Option>
    )
  }
  const count = (id: string) => counts?.disciplines[id] ?? 0
  const most = [...DISCIPLINE.keys()].sort((a, b) => count(b) - count(a))
  const filtered = sources.length > 0 || from !== '' || to !== '' || chosen.length > 0
  return (
    <aside className="sidebar" aria-label="Filters">
      <div className="options">
        <Tagline />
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
          {all
            ? AREAS.map((area) => {
                const ids = MEMBERS.get(area)!
                const n = ids.filter((d) => chosen.includes(d)).length
                const state = n === ids.length ? 'all' : n ? 'some' : 'none'
                return (
                  <div key={area} className="group" role="group" aria-label={area}>
                    <Option area state={state} onClick={() => (state === 'all' ? drop(ids) : add(ids))}>
                      {area}
                    </Option>
                    {ids.map(discipline)}
                  </div>
                )
              })
            : counts && most.filter((d, i) => i < LISTED || chosen.includes(d)).map(discipline)}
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

// A filter as a checkbox, struck through where only some of what it stands for
// is chosen, and set back where it would leave nothing.
function Option({
  state,
  count,
  area = false,
  onClick,
  children,
}: {
  state: 'all' | 'some' | 'none'
  count?: number
  area?: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      className={`option ${state}${area ? ' area-name' : ''}${count === 0 && state === 'none' ? ' zero' : ''}`}
      role="checkbox"
      aria-checked={state === 'some' ? 'mixed' : state === 'all'}
      onClick={onClick}
    >
      <Box state={state} />
      <span className="name">{children}</span>
      {count !== undefined && <span className="n">{count.toLocaleString('en-US')}</span>}
    </button>
  )
}

export function Box({ state }: { state: 'all' | 'some' | 'none' }) {
  return (
    <svg className="box" viewBox="0 0 16 16" aria-hidden="true">
      <rect x="1" y="1" width="14" height="14" rx="4" />
      {state !== 'none' && <path d={state === 'all' ? 'M4.5 8.2l2.4 2.4 4.6-5' : 'M4.75 8h6.5'} />}
    </svg>
  )
}
