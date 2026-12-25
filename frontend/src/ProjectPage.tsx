import { useEffect, useEffectEvent, useState } from 'react'
import { load, type Trouble } from './api/request.ts'
import { type ProjectResponse } from './api/types.ts'
import { Footer, Header, SITE } from './layout.tsx'
import { projectUrl, untitled } from './project.ts'
import { NameSearch } from './result/context.ts'
import { Result } from './result/Result.tsx'
import { SearchBox } from './search/SearchBox.tsx'
import { type Cause } from './telemetry.ts'
import { TroubleNotice } from './TroubleNotice.tsx'

// A shared project's page: the project with its abstracts open, then the
// projects most like it. Searching from here goes to the search page. Where
// the server drew the page already, drawn is what it drew it from. The project
// is asked for all the same, since that is what logs that the page was opened,
// but nothing on the page waits for the answer or says that none came.
export function ProjectPage({
  number,
  drawn,
  onSearch,
}: {
  number: string
  drawn: ProjectResponse | null
  onSearch: (q: string, cause?: Cause) => void
}) {
  const [data, setData] = useState(drawn)
  const [missing, setMissing] = useState(false)
  const [trouble, setTrouble] = useState<Trouble | null>(null)
  // How many times the visitor has asked for the page again.
  const [asked, setAsked] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    ;(async () => {
      try {
        const { resp } = await load(projectUrl(number), controller.signal, setTrouble)
        if (resp.status === 404) {
          setTrouble(null)
          setMissing(true)
          return
        }
        if (!resp.ok) throw new Error(`/api/project returned ${resp.status}`)
        const page: ProjectResponse = await resp.json()
        if (controller.signal.aborted) return
        setTrouble(null)
        setData(page)
        document.title = `${page.project.title ?? untitled(page.project)} — ${SITE}`
        // A link to another of a poster's listings shows the project's own number.
        if (String(page.project.share) !== number) window.history.replaceState(null, '', `/p/${page.project.share}`)
      } catch (e) {
        if (controller.signal.aborted) return
        console.error(e)
        setTrouble('broken')
      }
    })()
    return () => controller.abort()
  }, [number, asked])
  // What the visitor did on a drawn page before the app had come: what they
  // typed is searched, or the button they pressed is pressed again.
  const catchUp = useEffectEvent(() => {
    const typed = document.querySelector<HTMLInputElement>('.searchbox input')!.value
    if (typed) onSearch(typed)
    else window.pressed?.click()
    window.onclick = window.pressed = null
  })
  useEffect(() => catchUp(), [])

  return (
    <div className="page">
      <Header />
      <div className="controls">
        <SearchBox value="" onChange={(q, filled) => onSearch(q, filled)} once />
      </div>
      <main>
        <TroubleNotice
          trouble={data ? null : trouble}
          onAgain={() => {
            setTrouble('retrying')
            setAsked(asked + 1)
          }}
        />
        {missing && !data && <p className="notice error">No project has this link.</p>}
        {!data && !missing && !trouble && <p className="notice">Loading…</p>}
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
