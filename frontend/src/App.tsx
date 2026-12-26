import { useEffect, useState } from 'react'
import { begin } from './api/request.ts'
import { type Project } from './api/types.ts'
import { ProjectPage } from './ProjectPage.tsx'
import { arrive, type Known, push } from './kept.ts'
import { SITE } from './layout.tsx'
import { projectNumber } from './project.ts'
import { OpenProject } from './result/context.ts'
import { apiUrl, readUrl } from './search/query.ts'
import { SearchPage } from './search/SearchPage.tsx'
import { type Cause, searchHeaders } from './telemetry.ts'

// What only Safari's window has, and that of every browser on an iPhone. Opening
// a project in place hasn't been tried in them, so there a title loads its page.
const UNTRIED = 'GestureEvent'

// What the app shows: the search page or a project's, by its path, whether the
// visitor is back on it from another page (see kept.ts), and which move led to
// it, so that each shows a page of its own.
type At = {
  path: string
  // The cause of the search the search page opens on: typing on a project
  // page, or clicking a name, a tag or a discipline there, switches to it with
  // what was typed or clicked. Any other way onto the search page is a load.
  arrival: Cause
  resumed: boolean
  // What a result opened, or the page's HTML, already holds of a project's page.
  known: Known | null
  move: number
}

// drawn: the answer the server drew the page from, on a project's page that
// it drew (see main.tsx).
export function App({ drawn = null }: { drawn?: Known | null }) {
  const [at, setAt] = useState<At>(() => {
    arrive()
    return { path: window.location.pathname, arrival: 'load', resumed: false, known: drawn, move: 0 }
  })
  const number = projectNumber(at.path)
  const go = (to: Partial<At>) => {
    // Until the page has a title of its own, not the last one's.
    document.title = SITE
    setAt(({ move }) => ({ path: window.location.pathname, arrival: 'load', resumed: false, known: null, ...to, move: move + 1 }))
  }
  useEffect(() => {
    const back = () => {
      const resumed = arrive()
      // From one search to another made on the same page, the search page goes
      // by itself.
      if (resumed || number || projectNumber(window.location.pathname)) go({ resumed })
    }
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [number])
  // Typing on a project page switches to the search page in place, so results
  // show as on the search page; Back returns to the project.
  const search = (q: string, arrival: Cause = 'type') => {
    push(`/?${new URLSearchParams({ q })}`)
    go({ arrival })
  }
  // A tag or a discipline on a project page is a link to a search. Followed in
  // place, that starts a page, as it does where it is loaded (see kept.ts). The
  // search is sent before the page for it is drawn, which takes a slow phone a
  // tenth of a second.
  const follow = (url: string) => {
    push(url, true)
    begin(apiUrl(readUrl()), searchHeaders('filter'))
    go({ arrival: 'filter' })
  }
  // A result already holds all that its project's page shows of the project.
  const open = (project: Project) => {
    push(`/p/${project.share}`, true)
    go({ known: { project, similar: null } })
  }
  return (
    <OpenProject.Provider value={UNTRIED in window ? null : open}>
      {number ? (
        <ProjectPage key={at.move} number={number} known={at.known} resumed={at.resumed} onSearch={search} onFollow={follow} />
      ) : (
        <SearchPage key={at.move} arrival={at.arrival} resumed={at.resumed} />
      )}
    </OpenProject.Provider>
  )
}
