import { startTransition, useEffect, useEffectEvent, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { load, type Trouble } from '../api/request.ts'
import type { SearchResponse } from '../api/types.ts'
import { type Kept } from '../kept.ts'
import { type Cause, lastSeq, onScreen, searchHeaders } from '../telemetry.ts'
import { takeAhead } from './ahead.ts'
import { apiUrl, listUrl, PAGE, type Query, searchUrl } from './query.ts'
import { type Answer, firstFew, shown } from './shown.ts'

// A move to a search: the query, why it was made, for the query log, whether
// it is searched at once or after a pause in typing, and what was kept of the
// search, on a return to it. A changed filter is searched at once unless it
// follows another within that pause: an arrow key held on a year changes it
// many times a second, and only the first year and the last are searched. With
// no cause it isn't sent: what was kept will do.
export type Nav = { query: Query; cause: Cause | null; instant: boolean; kept?: Kept }

const DEBOUNCE_MS = 200
// How long the rest of the results wait for a frame with the first few, which
// a tab in the background does not draw.
const FRAME_MS = 1000

// Searches for each Nav as it comes, keeping the page's URL in step, and
// gives what the latest answer shows. A search returned to shows the answer
// kept of it, and is sent all the same, since that is what logs it: nothing on
// the page then waits for the answer or says that none came, and the same
// answer again changes nothing. So it is with a search that was asked for
// ahead, once either answer has come. A search for a page past the last, as
// from a link made when there were more results or fewer to a page, is not
// shown: onPastLast is told the last page instead.
//
// A page of results can take a slow phone a third of a second to draw, so the
// first few of a new one are shown before the rest: until those are drawn,
// first holds the ids of the results that are (see firstFew). Not where the
// page stays as far down as it is scrolled, which may be further than they
// reach: where the search is returned to or answered again, with the weaker
// matches or without, or staysPut says so.
export function useSearch(nav: Nav, onPastLast: (last: number) => void, staysPut: () => boolean) {
  const [answered, setAnswered] = useState<Answer | null>(nav.kept?.answer ?? null)
  const [loading, setLoading] = useState(false)
  const [trouble, setTrouble] = useState<Trouble | null>(null)
  const [first, setFirst] = useState<Set<string> | null>(null)
  const pastLast = useEffectEvent(onPastLast)
  const show = useEffectEvent((answer: Answer) => {
    const again = answered && listUrl(answer.request.query) === listUrl(answered.request.query)
    setFirst(again || document.hidden || staysPut() ? null : firstFew(answer.response.results, answered?.response.results))
    setAnswered(answer)
  })
  // When a filter was last changed.
  const filtered = useRef(-Infinity)
  const [latest, setLatest] = useState(nav)
  if (nav !== latest) {
    setLatest(nav)
    if (nav.kept) {
      setAnswered(nav.kept.answer)
      setFirst(null)
    }
  }

  useEffect(() => {
    const { query, cause, instant, kept } = nav
    const url = searchUrl(query, query.page)
    window.history.replaceState(window.history.state, '', url)
    // The log is told which results the visitor went back from.
    const left = onScreen.seq
    if (kept) onScreen.seq = kept.answer.request.seq
    if (!cause) return
    let wait = !instant
    if (cause === 'filter') {
      const now = performance.now()
      wait = now - filtered.current < DEBOUNCE_MS
      filtered.current = now
    }
    const controller = new AbortController()
    const ahead = takeAhead(query)
    const answer = (response: SearchResponse, seq: number) => {
      onScreen.seq = seq
      show({ request: { query, seq, url }, response, opened: new Set() })
      setTrouble(null)
    }
    const timer = setTimeout(
      async () => {
        setLoading(true)
        setTrouble((t) => (t === 'stopped' ? 'retrying' : t))
        // What was asked for ahead goes by the number of the search sent now,
        // unless that one's own answer comes first, which ends it.
        ahead?.answer.then((response) => {
          if (response && !ahead.turn.signal.aborted) answer(response, lastSeq())
        })
        try {
          const { resp, headers } = await load(apiUrl(query), controller.signal, setTrouble, () => searchHeaders(cause, left))
          if (!resp.ok) throw new Error(`/api/site/search returned ${resp.status}`)
          const response: SearchResponse = await resp.json()
          if (controller.signal.aborted) return
          ahead?.turn.abort()
          if (response.results.length === 0 && response.total > 0) {
            pastLast(Math.ceil(response.total / PAGE))
            return
          }
          answer(response, Number(headers['X-Seq']))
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
      ahead?.turn.abort()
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
  if (nav.kept || answered?.request.query === nav.query) return { answered, view, first, loading: false, trouble: null }
  return { answered, view, first, loading: loading && trouble !== 'stopped', trouble }
}
