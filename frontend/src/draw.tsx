import { renderToString } from 'react-dom/server'
import { type Project } from './api/types.ts'

// Draws a project's page as HTML in Node, with the app's own components, for
// the server to send (see scripts/draw.ts).

// What the app's modules read of the browser as they load and first draw.
// Nothing a project's page shows at first depends on it.
const page = { location: { pathname: '/p/1', search: '' }, history: {}, hidden: false, querySelector: () => null }
Object.assign(globalThis, { window: page, document: page, screen: {}, devicePixelRatio: 1, innerWidth: 0, innerHeight: 0 })

const { App } = await import('./App.tsx')
const { Result } = await import('./result/Result.tsx')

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
