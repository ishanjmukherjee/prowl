import { send } from '../api/request.ts'
import type { SearchResponse } from '../api/types.ts'
import { apiUrl, type Query } from './query.ts'

// The next page of results, asked for while the visitor nears the end of the
// one before, so that it is there when they press for it. As they may not,
// the query log leaves this request out, going by its cause, and the search is
// still sent once they do. It has one try, about which nothing is said, and
// isn't made for a visitor whose browser is set to save data.
type Ahead = {
  url: string
  turn: AbortController
  // Its answer, or null where none comes that has results to show.
  answer: Promise<SearchResponse | null>
}
let ahead: Ahead | undefined

export function askAhead(query: Query) {
  const url = apiUrl(query)
  const { connection } = navigator as { connection?: { saveData?: boolean } }
  if (ahead?.url === url || connection?.saveData) return
  ahead?.turn.abort()
  const { turn, answer } = send(url, { 'X-Cause': 'ahead' }, 'low')
  const read = async () => {
    const response: SearchResponse = await (await answer).json()
    return response.results.length ? response : null
  }
  ahead = { url, turn, answer: read().catch(() => null) }
}

// What was asked for ahead, if it is this search. Anything else is ended, as
// the visitor has gone elsewhere.
export function takeAhead(query: Query) {
  const taken = ahead
  ahead = undefined
  if (taken?.url === apiUrl(query)) return taken
  taken?.turn.abort()
}
