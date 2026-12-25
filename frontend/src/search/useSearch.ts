import { useEffect, useEffectEvent, useMemo, useState } from 'react'
import { load, type Trouble } from '../api/request.ts'
import type { SearchResponse } from '../api/types.ts'
import { type Cause, nextSeq, onScreen } from '../telemetry.ts'
import { apiParams, PAGE, type Query, searchUrl } from './query.ts'
import { type Request, shown } from './shown.ts'

// A move to a search: the query, why it was made, for the query log, and
// whether it is searched at once or after a pause in typing.
export type Nav = { query: Query; cause: Cause; instant: boolean }

const DEBOUNCE_MS = 200

// Searches for each Nav as it comes, keeping the page's URL in step, and
// gives what the latest answer shows. A search for a page past the last, as
// from a link made when there were more results or fewer to a page, is not
// shown: onPastLast is told the last page instead.
export function useSearch(nav: Nav, onPastLast: (last: number) => void) {
  const [answered, setAnswered] = useState<{ request: Request; response: SearchResponse } | null>(null)
  const [loading, setLoading] = useState(false)
  const [trouble, setTrouble] = useState<Trouble | null>(null)
  const pastLast = useEffectEvent(onPastLast)

  useEffect(() => {
    const { query, cause, instant } = nav
    const url = searchUrl(query, query.page)
    window.history.replaceState(null, '', url)
    const params = apiParams(query)
    const controller = new AbortController()
    const timer = setTimeout(
      async () => {
        setLoading(true)
        setTrouble((t) => (t === 'stopped' ? 'retrying' : t))
        try {
          // Each time it is sent, a search gets its next number, so that one
          // whose answer was lost on the way is in the query log as a search
          // never on screen, like one the next keystroke replaced.
          let seq = 0
          const numbered = () => {
            seq = nextSeq()
            const sent: Record<string, string> = { 'X-Seq': String(seq), 'X-Cause': cause }
            if (onScreen.seq !== null) sent['X-Shown'] = String(onScreen.seq)
            return sent
          }
          const resp = await load(`/api/search?${params}`, controller.signal, setTrouble, numbered)
          if (!resp.ok) throw new Error(`/api/search returned ${resp.status}`)
          const response: SearchResponse = await resp.json()
          if (controller.signal.aborted) return
          if (response.results.length === 0 && response.total > 0) {
            pastLast(Math.ceil(response.total / PAGE))
            return
          }
          onScreen.seq = seq
          setAnswered({ request: { query, seq, url }, response })
          setTrouble(null)
        } catch (e) {
          if (controller.signal.aborted) return
          console.error(e)
          setTrouble('broken')
        }
        setLoading(false)
      },
      instant ? 0 : DEBOUNCE_MS,
    )
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [nav])

  // Kept while the answer is, so that what is drawn from it, as the quotes
  // the results mark, changes only with it.
  const view = useMemo(() => answered && shown(answered.request, answered.response), [answered])
  return { view, loading: loading && trouble !== 'stopped', trouble }
}
