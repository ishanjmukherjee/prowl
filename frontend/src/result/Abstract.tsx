import { useContext, useLayoutEffect, useRef, useState } from 'react'
import { type Place, report } from '../telemetry.ts'
import { Quotes, useOpened } from './context.ts'
import { Links } from './Links.tsx'
import { Marked, People } from './Marked.tsx'
import { type Section } from './sections.ts'
import { type SourceLink } from './sourceLinks.ts'

// How far a click beside an abstract's Show more still counts as on it.
// Unlike a CSS hit area, which would lie over the text and stop a drag from
// ending on it, this takes plain clicks only and leaves a drag to select.
const MORE_REACH_X = 8
const MORE_REACH_Y = 10

export function Abstract({
  section,
  heading,
  people,
  links,
  place,
  open: initiallyOpen,
}: {
  section: Section
  heading: string | null
  people: string | null
  links: SourceLink[]
  place: Place
  open: boolean
}) {
  const [open, setOpen] = useOpened(section.key, initiallyOpen)
  // Whether the abstract runs past the clamp, so that it has more to show.
  const [overflows, setOverflows] = useState(false)
  const text = useRef<HTMLParagraphElement>(null)
  const body = useRef<HTMLSpanElement>(null)
  const more = useRef<HTMLButtonElement>(null)
  const quotes = useContext(Quotes)
  // Counts the abstract's lines, from its inline text's line boxes, and
  // counts again when the card's width changes.
  useLayoutEffect(() => {
    if (!body.current) return
    const measure = () => {
      const tops = new Set([...body.current!.getClientRects()].map((r) => Math.round(r.top)))
      const lines = Number(getComputedStyle(text.current!).getPropertyValue('--clamp-lines'))
      setOverflows(tops.size > lines)
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(text.current!)
    return () => observer.disconnect()
  }, [section.abstract])
  // Like find in page, open an abstract whose first quoted phrase is cut off.
  useLayoutEffect(() => {
    const mark = text.current?.querySelector('mark')
    if (mark && mark.getBoundingClientRect().bottom > text.current!.getBoundingClientRect().bottom) setOpen(true)
  }, [quotes, setOpen])
  return (
    <section
      className="abstract"
      onClick={(e) => {
        const button = more.current
        const target = e.target as Element
        if (!button || button.contains(target) || target.closest('a')) return
        if (!getSelection()?.isCollapsed) return
        const r = button.getBoundingClientRect()
        if (
          Math.abs(e.clientX - (r.left + r.right) / 2) <= r.width / 2 + MORE_REACH_X &&
          Math.abs(e.clientY - (r.top + r.bottom) / 2) <= r.height / 2 + MORE_REACH_Y
        )
          button.click()
      }}
    >
      {heading && (
        <h3>
          <Marked text={heading} />
        </h3>
      )}
      {people && (
        <p className="people">
          <People text={people} />
        </p>
      )}
      {section.abstract && (
        <div className="clamp">
          <p ref={text} className={open ? 'text' : 'text clamped'}>
            <span ref={body}>
              <Marked text={section.abstract} />
            </span>
          </p>
          {!open && overflows && (
            <button
              ref={more}
              className="more"
              aria-expanded="false"
              onClick={() => {
                report('expand', place, { record: section.key })
                setOpen(true)
              }}
            >
              Show more
            </button>
          )}
        </div>
      )}
      <Links links={links} />
    </section>
  )
}
