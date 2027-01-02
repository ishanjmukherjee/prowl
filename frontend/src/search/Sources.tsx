import { useLayoutEffect, useRef } from 'react'
import { type Source, SOURCES } from '../project.ts'
import { useEdges } from './useEdges.ts'

// The source filter: a row of chips, each choosing or dropping one source.
// Under a finger it is one line that scrolls sideways, as the disciplines'
// row is, and a choice that is out of view, as one made by a link or by a tag
// on a result, is scrolled to.
export function Sources({ chosen, onToggle }: { chosen: Source[]; onToggle: (source: Source) => void }) {
  const row = useRef<HTMLDivElement>(null)
  const edges = useEdges(row, '')
  const key = chosen.join()
  useLayoutEffect(() => {
    const el = row.current!
    const on = [...el.querySelectorAll<HTMLElement>('[aria-pressed=true]')]
    const { left, right } = el.getBoundingClientRect()
    const seen = (chip: HTMLElement) => {
      const r = chip.getBoundingClientRect()
      return r.left >= left && r.right <= right
    }
    if (!on.length || on.some(seen)) return
    const r = on[0].getBoundingClientRect()
    el.scrollLeft += (r.left + r.right) / 2 - (left + right) / 2
  }, [key])
  return (
    <div className={`sources${edges}`} ref={row} role="group" aria-label="Sources">
      {SOURCES.map(([value, label]) => {
        const on = chosen.includes(value)
        return (
          <button key={value} className={on ? 'chip on' : 'chip'} aria-pressed={on} onClick={() => onToggle(value)}>
            {label}
          </button>
        )
      })}
    </div>
  )
}
