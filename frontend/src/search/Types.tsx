import { useLayoutEffect, useRef } from 'react'
import { type Source, SOURCES } from '../project.ts'
import { useEdges } from './useEdges.ts'

// The types as a narrow window names and orders them, for different kinds of
// work to be in view at the row's start. Screen readers get the whole names.
const SHORT: [Source, string][] = [
  ['theses', 'Theses'],
  ['expo', 'Expo'],
  ['surg', 'Summer grants'],
  ['ay_urg', 'School-year grants'],
  ['nurj', 'Papers'],
  ['leopold', 'Leopold'],
]
const WHOLE = new Map<Source, string>(SOURCES)

// The source filter of a narrow window: a row of chips, each choosing or
// dropping one source, those chosen first. Under a finger it scrolls sideways,
// and goes back to its start, where the chosen are, when one more is chosen.
export function Types({ chosen, onToggle }: { chosen: Source[]; onToggle: (source: Source) => void }) {
  const row = useRef<HTMLDivElement>(null)
  const edges = useEdges(row, chosen.join())
  const before = useRef(chosen)
  useLayoutEffect(() => {
    if (chosen.some((s) => !before.current.includes(s))) row.current!.scrollLeft = 0
    before.current = chosen
  }, [chosen])
  const on = (s: Source) => chosen.includes(s)
  return (
    <div className={`types${edges}`} ref={row} role="group" aria-label="Type">
      {[...SHORT.filter(([s]) => on(s)), ...SHORT.filter(([s]) => !on(s))].map(([s, name]) => (
        <button key={s} className={on(s) ? 'chip on' : 'chip'} aria-label={WHOLE.get(s)} aria-pressed={on(s)} onClick={() => onToggle(s)}>
          {name}
        </button>
      ))}
    </div>
  )
}
