import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState } from 'react'
import { pageNumbers } from './pageNumbers.ts'

const PAGER_SPAN = 9 // the most page numbers the pager shows at once, where they fit
// How many fitted last. A pager drawn anew starts from that: more than fit
// widen a phone's page, which moves where it can be scrolled to.
let fitted = PAGER_SPAN

// Prev and Next around as many page numbers as fit in one row. The pages after
// strong, which hold weaker matches alone, are greyed and set off by a rule.
// Tells onNear when the visitor scrolls down to within a screen of it.
export function Pager({
  page,
  pages,
  strong,
  href,
  onGo,
  onNear,
}: {
  page: number
  pages: number
  strong: number | null
  href: (n: number) => string
  onGo: (n: number) => void
  onNear: () => void
}) {
  const [span, setSpan] = useState(fitted)
  const nav = useRef<HTMLElement>(null)
  // Every number is as wide as the widest page's, so how many fit does not
  // depend on which are shown. Counts again when the row's width changes.
  useLayoutEffect(() => {
    const row = nav.current!
    const fit = () => {
      const [prev, numbers, next] = [...row.children] as HTMLElement[]
      const slot = numbers.firstElementChild as HTMLElement
      const gap = parseFloat(getComputedStyle(row).columnGap)
      const numberGap = parseFloat(getComputedStyle(numbers).columnGap)
      // The side columns are equal, so each must hold the wider label.
      const side = (el: HTMLElement) => {
        const style = getComputedStyle(el)
        return el.offsetWidth + parseFloat(style.marginLeft) + parseFloat(style.marginRight)
      }
      const room = row.clientWidth - 2 * Math.max(side(prev), side(next)) - 2 * gap
      const fits = Math.floor((room + numberGap) / (slot.offsetWidth + numberGap))
      fitted = Math.max(1, Math.min(PAGER_SPAN, fits))
      setSpan(fitted)
    }
    fit()
    const observer = new ResizeObserver(fit)
    observer.observe(row)
    return () => observer.disconnect()
  }, [pages])
  // Only a scroll down from where the page was shown counts: crawlers load the
  // page and leave it there, and Back puts it where the visitor was by itself.
  const near = useEffectEvent(onNear)
  const here = href(page)
  useEffect(() => {
    let y = window.scrollY
    const scrolled = () => {
      const down = window.scrollY > y
      y = window.scrollY
      if (down && nav.current!.getBoundingClientRect().top < 2 * window.innerHeight) near()
    }
    window.addEventListener('scroll', scrolled, { passive: true })
    return () => window.removeEventListener('scroll', scrolled)
  }, [here])
  const numbers = pageNumbers(page, pages, span, strong)
  const weaker = (n: number) => strong !== null && n > strong
  const ends = numbers.findIndex(weaker)
  const look = (n: number, i: number) => [n === page && 'current', weaker(n) && 'weaker', i > 0 && i === ends && 'ends'].filter(Boolean).join(' ')
  // Plain links, so that a page can open in a new tab; a click stays in place.
  const link = (n: number, label: React.ReactNode, props: React.AnchorHTMLAttributes<HTMLAnchorElement> = {}) => (
    <a
      key={typeof label === 'number' ? label : undefined}
      href={href(n)}
      onClick={(e) => {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return
        e.preventDefault()
        onGo(n)
      }}
      {...props}
    >
      {label}
    </a>
  )
  // Shown dimmed at either end, so the row has the same shape on every page.
  const disabled = (label: string) => (
    <span className="step disabled" aria-disabled="true">
      {label}
    </span>
  )
  return (
    <nav ref={nav} className="pager" aria-label="Pages">
      {page > 1
        ? link(page - 1, 'Prev', { className: 'step', rel: 'prev', 'aria-label': 'Previous page' })
        : disabled('Prev')}
      <div className="numbers" style={{ '--digits': String(pages).length } as React.CSSProperties}>
        {numbers.map((n, i) =>
          n === page ? (
            <span key={n} className={look(n, i)} aria-current="page">
              {n}
            </span>
          ) : (
            link(n, n, {
              className: look(n, i) || undefined,
              'aria-label': `Page ${n}${weaker(n) ? ', weaker matches' : ''}`,
              title: weaker(n) ? 'Weaker matches' : undefined,
            })
          ),
        )}
      </div>
      {page < pages ? link(page + 1, 'Next', { className: 'step', rel: 'next' }) : disabled('Next')}
    </nav>
  )
}
