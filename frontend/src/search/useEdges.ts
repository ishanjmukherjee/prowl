import { type RefObject, useLayoutEffect, useState } from 'react'

// Which edges of a row that scrolls sideways hide more of it, as the classes
// that fade them: " before", " after", both or neither. key changes with what
// the row holds.
export function useEdges(row: RefObject<HTMLElement | null>, key: string) {
  const [edges, setEdges] = useState('')
  useLayoutEffect(() => {
    const el = row.current!
    const measure = () => {
      const before = el.scrollLeft > 1
      const after = el.scrollWidth - el.clientWidth - el.scrollLeft > 1
      setEdges(`${before ? ' before' : ''}${after ? ' after' : ''}`)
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
  }, [row, key])
  return edges
}
