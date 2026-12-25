import { useEffect, useState } from 'react'
import { ProjectPage } from './ProjectPage.tsx'
import { projectNumber } from './project.ts'
import { SearchPage } from './search/SearchPage.tsx'
import { type Cause } from './telemetry.ts'

export function App() {
  const [path, setPath] = useState(window.location.pathname)
  // The cause of the search the search page opens on: typing on a project
  // page, or clicking a name there, switches to it with what was typed or
  // clicked. Any other way onto the search page is a load.
  const [arrival, setArrival] = useState<Cause>('load')
  useEffect(() => {
    const back = () => {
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
    window.history.pushState(null, '', `/?${new URLSearchParams({ q })}`)
    setPath('/')
  }
  return <ProjectPage key={number} number={number} onSearch={search} />
}
