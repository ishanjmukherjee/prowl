import { type ReactNode, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { Counts } from '../api/types.ts'
import { choices } from '../disciplines.ts'
import { type Source } from '../project.ts'
import { ByArea } from './options.tsx'
import { type Query, yearsSaid } from './query.ts'
import { Types } from './Types.tsx'
import { Years } from './Years.tsx'

const LIST_MARGIN = 12 // kept clear between an open menu and the window's bottom

type Name = 'years' | 'field'

// The filters over the results, where the window is too narrow for the sidebar:
// one line of two menus, each of which says what is chosen in it, and the types
// as chips. Of several fields chosen, the first is named and the others counted.
//
// onOpen is told whether a menu is open. It stays open while it is chosen from,
// until a press outside it, its button again, or Escape.
export function Filters({
  query: { sources, from, to, disciplines },
  counts,
  onSource,
  onChange,
  onOpen,
}: {
  query: Query
  counts: Counts | undefined
  onSource: (source: Source) => void
  onChange: (edit: Partial<Query>) => void
  onOpen: (open: boolean) => void
}) {
  const [open, setOpen] = useState<Name | null>(null)
  const root = useRef<HTMLDivElement>(null)
  const panel = useRef<HTMLDivElement>(null)

  useEffect(() => {
    onOpen(open !== null)
    if (!open) return
    const outside = (e: PointerEvent) => {
      if (!(e.target as Element).closest('.menu, .dropdown')) setOpen(null)
    }
    const escape = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      setOpen(null)
      root.current!.querySelector<HTMLElement>('.menu[aria-expanded=true]')!.focus()
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open, onOpen])

  useLayoutEffect(() => {
    if (!open) return
    const el = panel.current!
    const room = () => window.innerHeight - el.getBoundingClientRect().top - LIST_MARGIN
    // The menu scrolls within what is left of the window below it.
    const size = () => {
      el.style.maxHeight = `${Math.max(room(), 0)}px`
    }
    // Where the whole menu does not fit, the page scrolls to make room for
    // it, at most until the row is just under the pinned search box.
    const pinned = document.querySelector<HTMLElement>('.controls')!.offsetHeight
    const short = Math.min(el.scrollHeight - room(), root.current!.getBoundingClientRect().top - pinned)
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    size()
    // It opens on the first of what is chosen.
    const on = el.querySelector<HTMLElement>('[aria-checked=true]')
    if (on && on.offsetTop + on.offsetHeight > el.clientHeight) el.scrollTop = on.offsetTop - el.clientHeight / 2
    if (short > 0) window.scrollBy({ top: short, behavior: still ? 'auto' : 'smooth' })
    window.addEventListener('resize', size)
    window.addEventListener('scroll', size, { passive: true })
    return () => {
      window.removeEventListener('resize', size)
      window.removeEventListener('scroll', size)
    }
  }, [open])

  const menu = (name: Name, label: string, said: string | null, more = 0): ReactNode => (
    <button
      className={said ? 'menu on' : 'menu'}
      aria-expanded={open === name}
      aria-controls={`menu-${name}`}
      aria-label={said ? `${label}: ${said}${more ? ` and ${more} more` : ''}` : label}
      onClick={() => setOpen(open === name ? null : name)}
    >
      <span className="said">
        <span className="name">{said ?? label}</span>
        {more > 0 && <small>+{more}</small>}
      </span>
      <svg viewBox="4.75 7.75 14.5 8.5" aria-hidden="true">
        <path d="M6 9l6 6 6-6" />
      </svg>
    </button>
  )
  const fields = choices(disciplines)
  return (
    <div className="filters" ref={root} role="group" aria-label="Filters">
      {menu('years', 'Years', yearsSaid(from, to))}
      {menu('field', 'Field', fields[0]?.label ?? null, fields.length - 1)}
      {open && (
        <div className={open === 'field' ? 'dropdown full' : 'dropdown'} id={`menu-${open}`} key={open} ref={panel}>
          {open === 'years' ? (
            <Years from={from} to={to} onChange={onChange} />
          ) : (
            <>
              {disciplines.length > 0 && (
                <button className="reset" onClick={() => onChange({ disciplines: [] })}>
                  Clear
                </button>
              )}
              <ByArea chosen={disciplines} counts={counts} onChange={(disciplines) => onChange({ disciplines })} />
            </>
          )}
        </div>
      )}
      <Types chosen={sources} onToggle={onSource} />
    </div>
  )
}
