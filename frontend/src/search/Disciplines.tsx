import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { AREAS, choices, DISCIPLINE, MEMBERS, offers } from '../disciplines.ts'

const LIST_MARGIN = 12 // kept clear between the open list and the window's bottom

// The discipline filter: a row of chips, each choosing or dropping one
// discipline, and a button that opens the list of them all by area, where an
// area's name chooses or drops all of its disciplines at once. Results are of
// any of the disciplines chosen, those filed under all that is chosen
// first (see Filed). The list draws a discipline none of the
// search's results are in as an outline; the row offers only those some are
// in.
//
// The row is one line: what is chosen (see choices), then the disciplines
// the search offers. With a mouse, an offered chip that doesn't fit in what
// is left of the line is left out, and a later, shorter one may take its
// place; chosen chips that don't fit are counted in a chip after those that
// do, which opens the list, where all that is chosen shows. Under a finger
// the row scrolls sideways instead, fading at an edge that hides more.
//
// A search that finds nothing offers nothing, and with nothing chosen the
// row is then empty: the button alone stands at its start and reads "Any
// discipline". It keeps the row's height, so the notice below does not move
// as a query stops matching.
export function Disciplines({
  offered,
  browsing,
  empty,
  chosen,
  onChange,
  changes,
  onOpen,
}: {
  offered: string[]
  browsing: boolean
  empty: string[]
  chosen: string[]
  onChange: (value: string[]) => void
  // What a chip in the row is given to change them. Those in the list are not,
  // as a mouse rests on many of them while the list is read.
  changes: (value: string[]) => React.ComponentProps<'button'>
  onOpen: (open: boolean) => void
}) {
  const [open, setOpen] = useState(false)
  // The chips left out of the row, how many of them are chosen, and whether
  // a scrolled row hides chips before or after those in view.
  const [fit, setFit] = useState({ out: '', uncounted: 0, before: false, after: false })
  const root = useRef<HTMLDivElement>(null)
  const rail = useRef<HTMLDivElement>(null)
  const opener = useRef<HTMLButtonElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const held = choices(chosen)
  const rest = offers(offered, chosen, browsing)
  const key = [...held.map((c) => c.key), '', ...rest].join('|')
  const bare = !held.length && !rest.length

  useLayoutEffect(() => {
    const el = rail.current!
    // A changed row is read from its start, where the chosen chips are.
    el.scrollLeft = 0
    // Lays the chips out by their widths, which do not depend on where the
    // row puts them. The row's children are the chosen chips, the chip that
    // counts those left out, then the offered ones.
    const measure = () => {
      const style = getComputedStyle(el)
      const gap = parseFloat(style.columnGap)
      const width = el.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight)
      const w = (i: number) => Math.ceil(el.children[i].getBoundingClientRect().width)
      const out: string[] = []
      let uncounted = 0
      if (style.flexWrap !== 'nowrap') {
        const count = w(held.length)
        let x = 0
        // A chosen chip is shown if the count of those after it still fits.
        let shown = 0
        while (shown < held.length) {
          const last = shown === held.length - 1
          if (x + w(shown) + (last ? 0 : gap + count) > width) break
          x += w(shown) + gap
          shown += 1
        }
        uncounted = held.length - shown
        out.push(...held.slice(shown).map((c) => c.key))
        rest.forEach((id, i) => {
          const wide = w(held.length + 1 + i)
          if (uncounted || x + wide > width) out.push(id)
          else x += wide + gap
        })
      }
      const next = {
        out: out.join('|'),
        uncounted,
        before: el.scrollLeft > 1,
        after: el.scrollWidth - el.clientWidth - el.scrollLeft > 1,
      }
      setFit((f) =>
        f.out === next.out && f.uncounted === next.uncounted && f.before === next.before && f.after === next.after
          ? f
          : next,
      )
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    el.addEventListener('scroll', measure, { passive: true })
    // The chips are wider or narrower once the page's font has loaded.
    let mounted = true
    document.fonts.ready.then(() => mounted && measure())
    return () => {
      mounted = false
      observer.disconnect()
      el.removeEventListener('scroll', measure)
    }
    // held and rest change only as key does.
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [key])

  useEffect(() => {
    onOpen(open)
    if (!open) return
    const el = list.current!
    const room = () => window.innerHeight - el.getBoundingClientRect().top - LIST_MARGIN
    // The list scrolls within what is left of the window below it.
    const size = () => {
      el.style.maxHeight = `${Math.max(room(), 0)}px`
    }
    // Where the whole list does not fit, the page scrolls to make room for
    // it, at most until the row is just under the pinned controls.
    const pinned = document.querySelector<HTMLElement>('.controls')!.offsetHeight
    const short = Math.min(el.scrollHeight - room(), root.current!.getBoundingClientRect().top - pinned)
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (short > 0) window.scrollBy({ top: short, behavior: still ? 'auto' : 'smooth' })
    size()
    const outside = (e: PointerEvent) => {
      if (!root.current!.contains(e.target as Node)) setOpen(false)
    }
    const escape = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      setOpen(false)
      opener.current!.focus()
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    window.addEventListener('resize', size)
    window.addEventListener('scroll', size, { passive: true })
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
      window.removeEventListener('resize', size)
      window.removeEventListener('scroll', size)
    }
  }, [open, onOpen])

  const without = (ids: string[]) => chosen.filter((d) => !ids.includes(d))
  const drop = (ids: string[]) => onChange(without(ids))
  const toggle = (id: string) => (chosen.includes(id) ? drop([id]) : onChange([...chosen, id]))
  const out = fit.out.split('|')
  const cross = (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M6 6l12 12M18 6L6 18" />
    </svg>
  )
  return (
    <div className={bare ? 'disciplines bare' : 'disciplines'} ref={root}>
      <div className={`rail${fit.before ? ' before' : ''}${fit.after ? ' after' : ''}`} ref={rail} role="group" aria-label="Disciplines">
        {held.map((c) => (
          <button
            key={c.key}
            className={c.area ? 'chip on whole-area' : 'chip on'}
            title={c.area ? c.ids.map((d) => DISCIPLINE.get(d)!.label).join(', ') : undefined}
            aria-pressed
            inert={out.includes(c.key)}
            {...changes(without(c.ids))}
          >
            {c.label}
            {cross}
          </button>
        ))}
        <button
          className="chip on count"
          inert={!fit.uncounted}
          aria-label={`${fit.uncounted} more chosen. Show all disciplines`}
          onClick={() => setOpen(!open)}
        >
          +{fit.uncounted}
        </button>
        {rest.map((id) => (
          <button key={id} className="chip" aria-pressed={false} inert={out.includes(id)} {...changes([...chosen, id])}>
            {DISCIPLINE.get(id)!.label}
          </button>
        ))}
      </div>
      <button
        className={open ? 'all open' : 'all'}
        ref={opener}
        aria-expanded={open}
        aria-controls="all-disciplines"
        aria-label={bare ? undefined : 'All disciplines'}
        onClick={() => setOpen(!open)}
      >
        {bare ? 'Any discipline' : 'More'}
        <svg viewBox="4.75 7.75 14.5 8.5" aria-hidden="true">
          <path d="M6 9l6 6 6-6" />
        </svg>
      </button>
      {open && (
        <div className="list" id="all-disciplines" ref={list} role="group" aria-label="All disciplines">
          <p className="hint">
            Choose disciplines or whole areas. Projects filed under all of them come first.
            {chosen.length > 0 && (
              <button className="reset" onClick={() => onChange([])}>
                Clear
              </button>
            )}
          </p>
          {AREAS.map((area) => {
            const ids = MEMBERS.get(area)!
            const n = ids.filter((d) => chosen.includes(d)).length
            const state = n === ids.length ? 'all' : n ? 'some' : 'none'
            return (
              <div key={area} className="area" role="group" aria-label={area}>
                <h2>
                  {/* Chooses the whole area, or drops it when it is all chosen. */}
                  <button
                    className={`whole ${state}`}
                    role="checkbox"
                    aria-checked={state === 'all' ? true : state === 'some' ? 'mixed' : false}
                    onClick={() => (state === 'all' ? drop(ids) : onChange([...chosen, ...ids.filter((d) => !chosen.includes(d))]))}
                  >
                    <svg viewBox="0 0 16 16" aria-hidden="true">
                      <rect x="1" y="1" width="14" height="14" rx="4" />
                      {state !== 'none' && <path d={state === 'all' ? 'M4.5 8.2l2.4 2.4 4.6-5' : 'M4.75 8h6.5'} />}
                    </svg>
                    {area}
                  </button>
                </h2>
                <div className="chips">
                  {ids.map((id) => {
                    const on = chosen.includes(id)
                    const none = !on && empty.includes(id)
                    return (
                      <button
                        key={id}
                        className={`chip${on ? ' on' : ''}${none ? ' none' : ''}`}
                        title={none ? 'No results' : undefined}
                        aria-pressed={on}
                        onClick={() => toggle(id)}
                      >
                        {DISCIPLINE.get(id)!.label}
                      </button>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
