import { type ReactNode } from 'react'
import type { Counts } from '../api/types.ts'
import { AREAS, DISCIPLINE, MEMBERS } from '../disciplines.ts'

type Fields = { chosen: string[]; counts: Counts | undefined; onChange: (chosen: string[]) => void }

const without = (chosen: string[], ids: string[]) => chosen.filter((d) => !ids.includes(d))

// One discipline, to choose or drop.
export function Field({ id, chosen, counts, onChange }: Fields & { id: string }) {
  const on = chosen.includes(id)
  return (
    <Option
      count={counts?.disciplines[id]}
      state={on ? 'all' : 'none'}
      onClick={() => onChange(on ? without(chosen, [id]) : [...chosen, id])}
    >
      {DISCIPLINE.get(id)!.label}
    </Option>
  )
}

// Every discipline by area, where an area's name chooses or drops all of its
// own at once.
export function ByArea({ chosen, counts, onChange }: Fields) {
  return AREAS.map((area) => {
    const ids = MEMBERS.get(area)!
    const n = ids.filter((d) => chosen.includes(d)).length
    const state = n === ids.length ? 'all' : n ? 'some' : 'none'
    return (
      <div key={area} className="group" role="group" aria-label={area}>
        <Option area state={state} onClick={() => onChange(state === 'all' ? without(chosen, ids) : [...without(chosen, ids), ...ids])}>
          {area}
        </Option>
        {ids.map((id) => (
          <Field key={id} id={id} chosen={chosen} counts={counts} onChange={onChange} />
        ))}
      </div>
    )
  })
}

// A filter as a checkbox, struck through where only some of what it stands for
// is chosen, and set back where it would leave nothing.
export function Option({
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

function Box({ state }: { state: 'all' | 'some' | 'none' }) {
  return (
    <svg className="box" viewBox="0 0 16 16" aria-hidden="true">
      <rect x="1" y="1" width="14" height="14" rx="4" />
      {state !== 'none' && <path d={state === 'all' ? 'M4.5 8.2l2.4 2.4 4.6-5' : 'M4.75 8h6.5'} />}
    </svg>
  )
}
