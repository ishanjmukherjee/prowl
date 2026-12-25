import { randomId } from './storage.ts'
import { type Answer } from './search/shown.ts'

// What the tab's latest history entries showed when the visitor left them, so
// that Back and Forward show it again at once, where the visitor was. It is
// kept in memory alone, so a page loaded again has none. An entry is known by
// the id push put in its state; the one the document was opened on has none.

// Where the visitor is on the page: at which result, and how far below the
// window's top that starts, since what is above it may have changed when they
// are back, as when the feedback question was put or closed. Where no result
// has gone past the top, how far down the page.
type Place = { result: number; top: number; y: number }

// An answer the visitor left, and where they were in it.
export type Kept = { answer: Answer; place: Place }

// How many entries are kept, the last ones left.
const MOST = 20
const kept = new Map<string | undefined, Kept>()
// The entry the page is on, and the answer it shows there, if any.
let entry: string | undefined
let answer: Answer | null = null

export function show(shown: Answer | null) {
  answer = shown
}

function leave() {
  if (!answer) return
  kept.delete(entry)
  kept.set(entry, { answer, place: place() })
  if (kept.size > MOST) kept.delete(kept.keys().next().value)
}

// Adds an entry to the tab's history, as every move that Back undoes does.
export function push(url: string) {
  leave()
  entry = randomId()
  window.history.pushState({ entry }, '', url)
}

// Takes in that the visitor went Back or Forward, before the page shows the
// entry they are on now. Once it has, calling it again does nothing.
export function arrive() {
  const now = window.history.state?.entry
  if (now !== entry) leave()
  entry = now
}

// What was kept of the entry the page is on. That is of use only if it answers
// the search in the page's URL: a filter changed just before the visitor left
// may have had no answer yet.
export function returned(url: string) {
  const left = kept.get(entry)
  return left?.answer.request.url === url ? left : undefined
}

const results = () => [...document.querySelectorAll('main .result')].map((el) => el.getBoundingClientRect())

function place(): Place {
  const y = window.scrollY
  const all = results()
  const result = all[0]?.top < 0 ? all.findIndex((r) => r.bottom > 0) : -1
  return { result, top: all[result]?.top ?? 0, y }
}

export function returnTo({ result, top, y }: Place) {
  const at = results()[result]
  window.scrollTo(0, at ? window.scrollY + at.top - top : y)
}
