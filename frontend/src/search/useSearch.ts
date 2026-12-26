import { startTransition, useEffect, useEffectEvent, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { load, type Trouble } from '../api/request.ts'
import type { SearchResponse } from '../api/types.ts'
import { type Cause, onScreen, searchHeaders } from '../telemetry.ts'
import { apiUrl, PAGE, type Query, searchUrl } from './query.ts'
import { firstFew, type Request, shown } from './shown.ts'

// A move to a search: the query, why it was made, for the query log, and
// whether it is searched at once or after a pause in typing. A changed filter
// is searched at once unless it follows another within that pause: an arrow
// key held on a year changes it many times a second, and only the first year
// and the last are searched.
export type Nav = { query: Query; cause: Cause; instant: boolean }

const DEBOUNCE_MS = 200
// How long the rest of the results wait for a frame with the first few, which
// a tab in the background does not draw.
const FRAME_MS = 1000

// The results the page came with (see frame.ts), as those of the search it
// sent, whose answer they start.
function cameWith({ query }: Nav) {
  if (!window.newest) return null
  const seq = Number(window.early?.headers['X-Seq'])
  return { request: { query, seq, url: searchUrl(query, query.page), partial: true }, response: window.newest }
}

// Searches for each Nav as it comes, keeping the page's URL in step, and
// gives what the latest answer shows. A search for a page past the last, as
// from a link made when there were more results or fewer to a page, is not
// shown: onPastLast is told the last page instead.
//
// A page of results can take a slow phone a third of a second to draw, so the
// first few of a new one are shown before the rest: until those are drawn,
// first holds the ids of the results that are (see firstFew). Not where the
// page stays as far down as it is scrolled, which may be further than they
// reach: where the same search is answered again, or staysPut says so.
export function useSearch(nav: Nav, onPastLast: (last: number) => void, staysPut: () => boolean) {
  const [answered, setAnswered] = useState<{ request: Request; response: SearchResponse } | null>(() => cameWith(nav))
  const [loading, setLoading] = useState(false)
  const [trouble, setTrouble] = useState<Trouble | null>(null)
  const [first, setFirst] = useState<Set<string> | null>(null)
  const pastLast = useEffectEvent(onPastLast)
  const show = useEffectEvent((answer: { request: Request; response: SearchResponse }) => {
    const again = answer.request.url === answered?.request.url
    setFirst(again || document.hidden || staysPut() ? null : firstFew(answer.response.results, answered?.response.results))
    setAnswered(answer)
  })
  // When a filter was last changed.
  const filtered = useRef(-Infinity)

  useEffect(() => {
    const { query, cause, instant } = nav
    const url = searchUrl(query, query.page)
    window.history.replaceState(null, '', url)
    let wait = !instant
    if (cause === 'filter') {
      const now = performance.now()
      wait = now - filtered.current < DEBOUNCE_MS
      filtered.current = now
    }
    const controller = new AbortController()
    const timer = setTimeout(
      async () => {
        setLoading(true)
        setTrouble((t) => (t === 'stopped' ? 'retrying' : t))
        try {
          const { resp, headers } = await load(apiUrl(query), controller.signal, setTrouble, () => searchHeaders(cause))
          if (!resp.ok) throw new Error(`/api/search returned ${resp.status}`)
          const response: SearchResponse = await resp.json()
          if (controller.signal.aborted) return
          if (response.results.length === 0 && response.total > 0) {
            pastLast(Math.ceil(response.total / PAGE))
            return
          }
          const seq = Number(headers['X-Seq'])
          onScreen.seq = seq
          show({ request: { query, seq, url }, response })
          setTrouble(null)
        } catch (e) {
          if (controller.signal.aborted) return
          console.error(e)
          setTrouble('broken')
        }
        setLoading(false)
      },
      wait ? DEBOUNCE_MS : 0,
    )
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [nav])

  // The rest are drawn once the first few are on screen, a little at a time, so
  // that a key pressed meanwhile is answered first.
  useLayoutEffect(() => {
    if (!first) return
    const rest = () => startTransition(() => setFirst(null))
    let timer = setTimeout(rest, FRAME_MS)
    const frame = requestAnimationFrame(() => {
      clearTimeout(timer)
      timer = setTimeout(rest)
    })
    return () => {
      cancelAnimationFrame(frame)
      clearTimeout(timer)
    }
  }, [first])

  // Kept while the answer is, so that what is drawn from it, as the quotes
  // the results mark, changes only with it.
  const view = useMemo(() => answered && shown(answered.request, answered.response), [answered])
  return { view, first, loading: loading && trouble !== 'stopped', trouble }
}
