import { type Project } from './api/types.ts'
import { type Asking } from './feedback/asking.ts'
import { type Answer } from './search/shown.ts'
import { randomId } from './storage.ts'
import { onScreen } from './telemetry.ts'

// What the tab's latest history entries showed when the visitor left them, so
// that Back and Forward show it again at once, where the visitor was. It is
// kept in memory alone, so a page loaded again has none. An entry is known by
// the id push put in its state; the one the document was opened on has none.
//
// Each project opened from a result starts a page, to which the searches made
// from it belong, and so does each tag or discipline followed from a project.
// Back from one page to another is for the log what it is where each is loaded
// and the browser keeps those left in memory: nothing is asked for again, and
// results on screen go by the number they had.

// Where the visitor is on the page: at which result, and how far below the
// window's top that starts, since what is above it may have changed when they
// are back, as when the feedback question was put or closed. Where no result
// has gone past the top, how far down the page. Also how far the row of
// disciplines is scrolled, and which of the results' links has the focus, if
// one has.
type Place = { result: number; top: number; y: number; row: number; link: number }

// What an entry shows: a search's answer, with the feedback question if it was
// put, or what is known of a project's page: the project, and those like it once
// they have come.
export type List = { answer: Answer; asking: Asking | null }
export type Known = { project: Project; similar: Project[] | null }
export type Page = Known & { opened: Set<string> }

// What the visitor left, where they were in it, and onScreen's number then.
type Left = { place: Place; seq: number | null }
export type Kept = List & Left

// How many entries are kept, the last ones left.
const MOST = 20
const kept = new Map<string | undefined, (List | Page) & Left>()
// The entry the tab is on and what it shows, if anything yet, the page that
// belongs to, by the entry that started it, and whether the visitor came to it
// from another page by Back or Forward.
let entry: string | undefined
let shown: List | Page | null = null
let page: string | undefined
let resumed = false

export function show(now: List | Page | null) {
  shown = now
}

function leave() {
  if (!shown) return
  kept.delete(entry)
  kept.set(entry, { ...shown, place: place(), seq: onScreen.seq })
  if (kept.size > MOST) kept.delete(kept.keys().next().value)
}

// Adds an entry to the tab's history, as every move that Back undoes does,
// which may start a page.
export function push(url: string, starts = false) {
  leave()
  entry = randomId()
  if (starts) {
    page = entry
    onScreen.seq = null
  }
  window.history.pushState({ entry, page }, '', url)
}

// Takes in which entry the tab is on, as the app starts and when the visitor
// went Back or Forward, before that is shown. Once it has, calling it again
// changes nothing. Gives resumed.
export function arrive() {
  const now = window.history.state
  if (now?.entry === entry) return resumed
  leave()
  entry = now?.entry
  resumed = now?.page !== page
  page = now?.page
  if (resumed) onScreen.seq = kept.get(entry)?.seq ?? null
  return resumed
}

// What was kept of the entry the tab is on, if it is what the page's URL names:
// a filter changed just before the visitor left may have had no answer yet, and
// an entry whose state another script wrote over is taken for the first.
export function returned(url: string): Kept | undefined {
  const left = kept.get(entry)
  return left && 'answer' in left && left.answer.request.url === url ? left : undefined
}
export function returnedPage(number: string): (Page & Left) | undefined {
  const left = kept.get(entry)
  return left && 'project' in left && String(left.project.share) === number ? left : undefined
}

const results = () => [...document.querySelectorAll('main .result')].map((el) => el.getBoundingClientRect())
const links = () => [...document.querySelectorAll<HTMLElement>('main .result a')]
const row = () => document.querySelector('.disciplines .rail')

function place(): Place {
  const y = window.scrollY
  const all = results()
  const result = all[0]?.top < 0 ? all.findIndex((r) => r.bottom > 0) : -1
  return { result, top: all[result]?.top ?? 0, y, row: row()?.scrollLeft ?? 0, link: links().indexOf(document.activeElement as HTMLElement) }
}

export function returnTo({ result, top, y, row: x, link }: Place) {
  const at = results()[result]
  window.scrollTo(0, at ? window.scrollY + at.top - top : y)
  row()?.scrollTo(x, 0)
  // Unless they have gone on to something else, as the search box.
  if (document.activeElement === document.body) links()[link]?.focus({ preventScroll: true })
}
