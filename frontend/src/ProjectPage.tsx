import { useEffect, useState } from 'react'
import { failure, get } from './api/request.ts'
import { type ProjectResponse } from './api/types.ts'
import { Footer, Header, SITE } from './layout.tsx'
import { untitled } from './project.ts'
import { NameSearch } from './result/context.ts'
import { Result } from './result/Result.tsx'
import { SearchBox } from './search/SearchBox.tsx'
import { type Cause } from './telemetry.ts'

// A shared project's page: the project with its abstracts open, then the
// projects most like it. Searching from here goes to the search page.
export function ProjectPage({ number, onSearch }: { number: string; onSearch: (q: string, cause?: Cause) => void }) {
  const [data, setData] = useState<ProjectResponse | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    ;(async () => {
      try {
        const resp = await get(`/api/project/${number}`, controller.signal)
        if (resp.status === 404) {
          setError('No project has this link.')
          return
        }
        if (!resp.ok) throw new Error(`/api/project returned ${resp.status}`)
        const page: ProjectResponse = await resp.json()
        setData(page)
        document.title = `${page.project.title ?? untitled(page.project)} — ${SITE}`
        // A link to another of a poster's listings shows the project's own number.
        if (String(page.project.share) !== number) window.history.replaceState(null, '', `/p/${page.project.share}`)
      } catch (e) {
        if (controller.signal.aborted) return
        setError(failure(e))
      }
    })()
    return () => controller.abort()
  }, [number])

  return (
    <div className="page">
      <Header />
      <div className="controls">
        <SearchBox value="" onChange={(q, filled) => onSearch(q, filled)} once />
      </div>
      <main>
        {error && <p className="notice error">{error}</p>}
        {!data && !error && <p className="notice">Loading…</p>}
        {data && (
          <NameSearch.Provider value={(name) => onSearch(name, 'name')}>
            <Result project={data.project} place={{ on: 'project' }} open />
            {data.similar.length > 0 && <h2 className="section">Similar projects</h2>}
            {data.similar.map((p, i) => (
              <Result key={p.id} project={p} place={{ on: 'similar', rank: i + 1 }} />
            ))}
          </NameSearch.Provider>
        )}
      </main>
      <Footer />
    </div>
  )
}
