import { useEffect, useState } from 'react'
import { type ProjectResponse } from './api/types.ts'
import { ProjectPage } from './ProjectPage.tsx'
import { arrive, push } from './kept.ts'
import { projectNumber } from './project.ts'
import { SearchPage } from './search/SearchPage.tsx'
import { type Cause } from './telemetry.ts'

// drawn: the answer the server drew the page from, on a project's page that
// it drew (see main.tsx). A document opened on one project shows no other,
// since a link to another loads its page, so it holds whenever a project is
// shown, also on Back from a search.
export function App({ drawn = null }: { drawn?: ProjectResponse | null }) {
  const [path, setPath] = useState(window.location.pathname)
  // The cause of the search the search page opens on: typing on a project
  // page, or clicking a name there, switches to it with what was typed or
  // clicked. Any other way onto the search page is a load.
  const [arrival, setArrival] = useState<Cause>('load')
  useEffect(() => {
    const back = () => {
      arrive()
      setArrival('load')
      setPath(window.location.pathname)
    }
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [])
  const number = projectNumber(path)
  if (!number) return <SearchPage arrival={arrival} />
  // Typing on a project page switches to the search page in place, so results
  // show as on the search page; Back returns to the project.
  const search = (q: string, cause: Cause = 'type') => {
    setArrival(cause)
    push(`/?${new URLSearchParams({ q })}`)
    setPath('/')
  }
  return <ProjectPage key={number} number={number} drawn={drawn} onSearch={search} />
}
