import { useEffect, useEffectEvent, useLayoutEffect, useState } from 'react'
import { changed, load, type Trouble } from './api/request.ts'
import { type ProjectResponse } from './api/types.ts'
import { useDoubled } from './doubled.ts'
import { type Known, type Page, returnedPage, returnTo, show } from './kept.ts'
import { Footer, Header, SITE } from './layout.tsx'
import { projectUrl, untitled } from './project.ts'
import { NameSearch, Opened } from './result/context.ts'
import { Result } from './result/Result.tsx'
import { SearchBox } from './search/SearchBox.tsx'
import { type Cause } from './telemetry.ts'
import { TroubleNotice } from './TroubleNotice.tsx'

// A project's page: the project with its abstracts open, then the projects
// most like it. Searching from here, or following a tag or a discipline, goes
// to the search page. What is known of the page, or was kept of it, is shown at
// once. The project is asked for all the same, since that is what logs that the
// page was opened, but once the page is whole nothing on it waits for the answer
// or says that none came. Only on a return to it from another page (see kept.ts)
// is it not asked for again.
export function ProjectPage({
  number,
  known,
  resumed,
  onSearch,
  onFollow,
}: {
  number: string
  known: Known | null
  resumed: boolean
  onSearch: (q: string, cause?: Cause) => void
  onFollow: (url: string) => void
}) {
  const [kept] = useState(() => returnedPage(number))
  const [data, setData] = useState<Page | null>(kept ?? (known && { ...known, opened: new Set() }))
  const [missing, setMissing] = useState(false)
  const [trouble, setTrouble] = useState<Trouble | null>(null)
  // How many times the visitor has asked for the page again.
  const [asked, setAsked] = useState(0)
  const whole = resumed && !!kept?.similar
  useEffect(() => {
    if (whole) return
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
        setData((was) => ({ ...page, opened: was?.opened ?? new Set() }))
        // A link to another of a poster's listings shows the project's own number.
        if (String(page.project.share) !== number)
          window.history.replaceState(window.history.state, '', `/p/${page.project.share}`)
      } catch (e) {
        if (controller.signal.aborted) return
        console.error(e)
        setTrouble('broken')
      }
    })()
    return () => controller.abort()
  }, [number, asked, whole])
  useLayoutEffect(() => {
    if (data) document.title = `${data.project.title ?? untitled(data.project)} — ${SITE}`
    show(data)
    return () => show(null)
  }, [data])
  // A page opened in place starts as one loaded does, at its top, and a screen
  // reader reads its heading.
  const opened = !kept && known && !known.similar
  useLayoutEffect(() => {
    if (kept) returnTo(kept.place)
    if (!opened) return
    window.scrollTo(0, 0)
    const heading = document.querySelector<HTMLElement>('main h2')!
    heading.tabIndex = -1
    heading.focus({ preventScroll: true })
  }, [kept, opened])
  // Loaded again, the browser puts the page back where it was, which it leaves
  // to the search page there.
  useEffect(() => {
    window.history.scrollRestoration = 'auto'
  }, [])
  // What the visitor did on a drawn page before the app had come: what they
  // typed is searched, or the button they pressed is pressed again.
  const catchUp = useEffectEvent(() => {
    const typed = document.querySelector<HTMLInputElement>('.searchbox input')!.value
    if (typed) onSearch(typed)
    else window.pressed?.click()
    window.onclick = window.pressed = null
  })
  useEffect(() => catchUp(), [])

  // A plain click on a tag or a discipline shows its search in place, unless
  // the server has another app by now (see api/request.ts).
  const follow = (e: React.MouseEvent) => {
    const link = (e.target as Element).closest('a.tag, .filed a')
    if (!link || changed || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return
    e.preventDefault()
    onFollow(link.getAttribute('href')!)
  }

  // What becomes of what is still to come, said where that goes: the similar
  // projects, under the project, or the whole page.
  const partial = data !== null && !data.similar
  const waiting = (
    <>
      <TroubleNotice
        trouble={data?.similar ? null : trouble}
        onAgain={() => {
          setTrouble('retrying')
          setAsked(asked + 1)
        }}
      />
      {!data?.similar && !missing && !trouble && <p className="notice">Loading…</p>}
    </>
  )

  return (
    <div className="page" onClickCapture={useDoubled(!!opened)}>
      <Header />
      <div className="controls">
        <SearchBox value="" onChange={(q, filled) => onSearch(q, filled)} once />
      </div>
      <main onClick={follow}>
        {!partial && waiting}
        {missing && !data && <p className="notice error">No project has this link.</p>}
        {data && (
          <NameSearch.Provider value={(name) => onSearch(name, 'name')}>
            <Opened.Provider value={data.opened}>
              <Result project={data.project} place={{ on: 'project' }} open />
              {(data.similar ? data.similar.length > 0 : !missing) && <h2 className="section">Similar projects</h2>}
              {data.similar?.map((p, i) => (
                <Result key={p.id} project={p} place={{ on: 'similar', rank: i + 1 }} />
              ))}
            </Opened.Provider>
          </NameSearch.Provider>
        )}
        {partial && waiting}
      </main>
      <Footer />
    </div>
  )
}
