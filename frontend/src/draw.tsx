import { renderToString } from 'react-dom/server'
import { type Project } from './api/types.ts'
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
// with these parameters and an index of so many projects.
export function arrival(params: string, projects: number) {
  const { location, querySelector } = page
  Object.assign(page, { location: { pathname: '/', search: params }, querySelector: () => ({ content: String(projects) }) })
  const html = renderToString(<App />)
  Object.assign(page, { location, querySelector })
  return html
}

// What the app says of a trouble, without the region it says it in.
const notice = (trouble: 'stopped' | 'broken') =>
  renderToString(<TroubleNotice trouble={trouble} onAgain={() => {}} />).match(/<p.*<\/p>/)![0]

// A function as a script's text, called with these.
const called = (f: (...given: never[]) => void, ...given: unknown[]) =>
  `(${f})(...${JSON.stringify(given).replaceAll('<', '\\u003c')})`

// The script that shows the search page's frame, and watches for the app's.
export function search(projects: number) {
  const empty = arrival('', projects)
  const asked = arrival('?q=x', projects).replace(' value="x"', ' value=""')
  let start = 0
  while (empty[start] === asked[start]) start++
  let end = 0
  while (empty.at(-1 - end) === asked.at(-1 - end)) end++
  const parts = [empty.slice(0, start), empty.slice(start, -end), asked.slice(start, -end), empty.slice(-end)]
  const show = called(showFrame, ...parts, FILTERS, MAX_QUERY)
  const ids = SOURCES.map(([s]) => s)
  const watch = called(watchScript, notice('stopped'), notice('broken'), ids, [`${FIRST_YEAR}`, `${LAST_YEAR}`])
  return `<script>${show};${watch}</script>`
}
