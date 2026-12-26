import { renderToString } from 'react-dom/server'
import { type Project, type SearchResponse } from './api/types.ts'
import { FIRST_YEAR, LAST_YEAR, SOURCES } from './project.ts'
import { showFrame, watchScript } from './search/frame.ts'
import { FILTERS, MAX_QUERY } from './search/query.ts'

// Draws pages as HTML in Node, with the app's own components, for the server
// to send (see scripts/draw.ts): a project's, and the search page's frame.

// What the app's modules read of the browser as they load and first draw.
// Nothing a project's page shows at first depends on it.
const page = {
  location: { pathname: '/p/1', search: '' },
  history: {},
  hidden: false,
  querySelector: (): { content: string } | null => null,
}
Object.assign(globalThis, { window: page, document: page, screen: {}, devicePixelRatio: 1, innerWidth: 0, innerHeight: 0 })

const { App } = await import('./App.tsx')
const { Result } = await import('./result/Result.tsx')
const { TroubleNotice } = await import('./TroubleNotice.tsx')

// A project as its own page shows it (open), or as another's page shows it
// among the projects like it.
export const card = (project: Project, open: boolean) =>
  renderToString(<Result project={project} place={{ on: open ? 'project' : 'similar' }} open={open} />)

export const whole = (project: Project, similar: Project[]) => renderToString(<App drawn={{ project, similar }} />)

// The page around its cards: what comes before the project's, between it and
// the similar ones, and after those. Any two projects give the same.
export function frame(project: Project, similar: Project): string[] {
  const parts = whole(project, [similar])
    .split(card(project, true))
    .flatMap((part) => part.split(card(similar, false)))
  if (parts.length !== 3) throw new Error('a project’s page doesn’t hold its cards as they are drawn alone')
  return parts
}

// The search page as the app first draws it, before any answer, at an address
// with these parameters and an index of so many projects. newest is the
// results it has already, if any.
export function arrival(params: string, projects: number, newest: SearchResponse | null = null) {
  const { location, querySelector } = page
  Object.assign(page, { location: { pathname: '/', search: params }, querySelector: () => ({ content: String(projects) }), newest })
  const html = renderToString(<App />)
  Object.assign(page, { location, querySelector, newest: null })
  return html
}

// What the app says of a trouble, without the region it says it in.
const notice = (trouble: 'stopped' | 'broken') =>
  renderToString(<TroubleNotice trouble={trouble} onAgain={() => {}} />).match(/<p.*<\/p>/)![0]

// A function as a script's text, called with these.
const called = (f: (...given: never[]) => void, ...given: unknown[]) =>
  `(${f})(...${JSON.stringify(given).replaceAll('<', '\\u003c')})`

// Where two pages differ: what comes before that, what each has there, and
// what comes after.
function apart(a: string, b: string) {
  let start = 0
  while (a[start] === b[start]) start++
  const most = Math.min(a.length, b.length) - start
  let end = 0
  while (end < most && a.at(-1 - end) === b.at(-1 - end)) end++
  return [a.slice(0, start), a.slice(start, -end), b.slice(start, -end), a.slice(-end)]
}

// How many results the search page has before the app comes: enough to fill a
// window 1,400 px high, however short they are.
const DRAWN = 6

// The answer to a search for every project, but with the newest few alone.
export const latest = (projects: number, newest: Project[]): SearchResponse => ({
  results: newest.slice(0, DRAWN).map((project) => ({ ...project, named: [] })),
  total: projects,
  weaker: 0,
  disciplines: [],
  empty: [],
  filed: null,
  read: [],
})

// The script that shows the search page's frame, and watches for the app's,
// for an index of so many projects, of which newest are the first in its order.
export function search(projects: number, newest: Project[]) {
  const answer = latest(projects, newest)
  const plain = arrival('', projects)
  const [start, empty, asked] = apart(plain, arrival('?q=x', projects).replace(' value="x"', ' value=""'))
  const [before, , results, end] = apart(plain, arrival('', projects, answer))
  const rest = before.slice(start.length + empty.length)
  const show = called(showFrame, start, empty, asked, rest, results, end, FILTERS, MAX_QUERY, answer)
  const ids = SOURCES.map(([s]) => s)
  const watch = called(watchScript, notice('stopped'), notice('broken'), ids, [`${FIRST_YEAR}`, `${LAST_YEAR}`])
  return `<script>${show};${watch}</script>`
}
