import { keep, randomId, recall } from './storage.ts'

// What the query log (the backend's querylog) is told about this tab.
//
// A visit is one tab's stay: a random id kept in sessionStorage, which ends
// with the tab, so the log can tell which searches and clicks were one
// visitor's without knowing who they are or following them to another day.
// Its searches are numbered in order, also across the tab's page loads.
// Where the browser refuses storage, both last until the page is left.

export function visit() {
  let id = recall('visit')
  if (!id) {
    id = randomId()
    keep('visit', id)
  }
  return id
}

function nextSeq() {
  const seq = Number(recall('seq') ?? 0) + 1
  keep('seq', String(seq))
  return seq
}

// Whether this browser is one the site is built and tested on, whose searches
// the log sets apart from visitors': opening /?internal=1 once marks it so
// from then on, and /?internal=0 unmarks it.
export const internal = (() => {
  try {
    const mark = new URLSearchParams(window.location.search).get('internal')
    if (mark === '1') window.localStorage.setItem('internal', '1')
    if (mark === '0') window.localStorage.removeItem('internal')
    return window.localStorage.getItem('internal') === '1'
  } catch {
    return false
  }
})()

// The browser's time zone, as Intl names it. The first use of Intl on a page
// holds up a slow phone some 50 ms, here before anything is drawn, so a
// browser that has Temporal is asked through that. Chromium's answers "UTC"
// for GMT too, which Intl names otherwise, so then Intl is still asked.
function timeZone() {
  const tz = typeof Temporal === 'undefined' ? 'UTC' : Temporal.Now.timeZoneId()
  return tz === 'UTC' ? Intl.DateTimeFormat().resolvedOptions().timeZone : tz
}

// What the browser says of where it is and what it shows, for the log's
// visits table (see backend/visitors.py): its time zone, first language,
// screen and window, and the site that linked here, if another.
export const clientInfo = (() => {
  const info = new URLSearchParams()
  try {
    const tz = timeZone()
    if (tz) info.set('tz', tz)
  } catch {
    // Left out.
  }
  if (navigator.language) info.set('lang', navigator.language)
  info.set('screen', `${screen.width}x${screen.height}@${Math.round(devicePixelRatio * 100) / 100}`)
  info.set('view', `${innerWidth}x${innerHeight}`)
  try {
    const from = document.referrer ? new URL(document.referrer).hostname : ''
    if (from && from !== location.hostname) info.set('ref', from)
  } catch {
    // Left out.
  }
  return info.toString()
})()

// The headers that tell the log whose request this is.
export function visitHeaders(): Record<string, string> {
  const headers = { 'X-Visit': visit(), 'X-Client': clientInfo }
  return internal ? { ...headers, 'X-Internal': '1' } : headers
}

// Why a search was sent: the page opened on it (as from a link), the query
// was typed, a name on a result was clicked, a name was completed in the
// search box, the example query it showed was taken, a filter was changed, a
// page of results was chosen, the weaker matches were shown or left out, the
// results were put in another order, or the visitor went back or forward to
// it.
export type Cause =
  | 'load'
  | 'type'
  | 'name'
  | 'complete'
  | 'example'
  | 'filter'
  | 'page'
  | 'back'
  | 'weaker'
  | 'sort'
  | 'verbatim'
  | 'spelling'

// The number of the search whose results are on screen, if any are.
export const onScreen: { seq: number | null } = { seq: null }

// The headers that tell the log of a search, which gets its next number each
// time it is sent, so that one whose answer was lost on the way is in the log
// as a search never on screen, like one the next keystroke replaced.
export function searchHeaders(cause: Cause) {
  const headers: Record<string, string> = { 'X-Seq': String(nextSeq()), 'X-Cause': cause }
  if (onScreen.seq !== null) headers['X-Shown'] = String(onScreen.seq)
  return headers
}

// Where a result is on the page: among a search's results (with the search's
// number and the result's rank in the whole ranking, from 1), the project its
// page is for, or one of the similar projects under it (with its rank there).
export type Place = { project: string; on: 'search' | 'project' | 'similar'; seq?: number; rank?: number }

// Tells the log what a visitor did with a result. A beacon is still sent
// when the click itself leaves the page.
export function report(
  kind: 'click' | 'expand' | 'share',
  place: Place,
  more: { link?: string; record?: string } = {},
) {
  beacon(JSON.stringify({ kind, visit: visit(), internal, ...place, ...more, client: clientInfo }))
}

// Why the feedback question was put: the visitor came back from a link they
// followed out of a result, or a search's results had been on screen a while.
export type AskCause = 'back' | 'wait'

// Tells the log what became of the feedback question: it came into view, or
// the visitor closed it.
export function reportAsk(kind: 'ask' | 'dismiss', cause: AskCause) {
  beacon(JSON.stringify({ kind, visit: visit(), internal, seq: onScreen.seq, cause, client: clientInfo }))
}

function beacon(body: string) {
  try {
    if (navigator.sendBeacon?.('/api/event', body)) return
  } catch {
    // Try a plain request instead.
  }
  fetch('/api/event', { method: 'POST', body, keepalive: true }).catch(() => {})
}
