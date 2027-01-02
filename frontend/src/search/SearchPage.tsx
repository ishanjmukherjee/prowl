import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Ask } from '../feedback/Ask.tsx'
import { useAsk } from '../feedback/asking.ts'
import { Feedback } from '../feedback/Feedback.tsx'
import { arrive, push as pushEntry, returned, returnTo, show } from '../kept.ts'
import { Footer, Header, SITE } from '../layout.tsx'
import { projectNumber, type Source, SOURCES } from '../project.ts'
import { Filter, NameSearch, Opened, Quotes } from '../result/context.ts'
import { Result } from '../result/Result.tsx'
import { type Cause } from '../telemetry.ts'
import { TroubleNotice } from '../TroubleNotice.tsx'
import { useMedia } from '../useMedia.ts'
import { askAhead } from './ahead.ts'
import { Disciplines } from './Disciplines.tsx'
import { Pager } from './Pager.tsx'
import { Program } from './Program.tsx'
import { listUrl, MAX_QUERY, PAGE, type Query, readUrl, searchUrl } from './query.ts'
import { SearchBox } from './SearchBox.tsx'
import { FEW } from './shown.ts'
import { Sidebar } from './Sidebar.tsx'
import { Sources } from './Sources.tsx'
import { End, Part, Tally } from './Tally.tsx'
import { type Nav, useSearch } from './useSearch.ts'
import { Years } from './Years.tsx'

// A new query starts from the first page, and leaves out the weaker matches
// and its words as typed again.
const fresh = (q: string) => ({ q, page: 1, all: false, verbatim: false })

// The move to the search in the page's URL. On a return from another page (see
// kept.ts), the search isn't sent again if its results were kept.
function toUrl(cause: Cause, resumed = false): Nav {
  const query = readUrl()
  const kept = returned(searchUrl(query, query.page))
  return { query, cause: resumed && kept ? null : cause, instant: true, kept }
}

export function SearchPage({ arrival, resumed }: { arrival: Cause; resumed: boolean }) {
  const [nav, setNav] = useState(() => toUrl(arrival, resumed))
  const { query } = nav
  // Whether the filters fit beside the results, and the feedback button, which
  // then floats in the corner (see the stylesheet), beside both.
  const beside = useMedia('(min-width: 880px)')
  const apart = useMedia('(min-width: 1140px)')
  const { q, sources, from, to, disciplines, page } = query
  // Whether the list of every discipline is open. New results then leave the
  // page where it is, so the list does not move while it is chosen from.
  const listOpen = useRef(false)
  const onListOpen = useCallback((open: boolean) => {
    listOpen.current = open
  }, [])

  const { answered, view, first, loading, trouble } = useSearch(
    nav,
    (last) => setNav({ query: { ...query, page: last }, cause: 'page', instant: true }),
    () => listOpen.current,
  )

  // Every move to another search, as typed, chosen or followed. One that is
  // not typed is searched at once, and one that is followed (a page, a name,
  // a reading of the query, the weaker matches) is its own history entry, so
  // that Back returns to the search before. Filters and the order last over
  // new queries.
  function go(edit: Partial<Query>, { cause, push = false, instant = true }: { cause: Cause; push?: boolean; instant?: boolean }) {
    const next = { ...query, ...edit }
    if (push) pushEntry(searchUrl(next, next.page))
    setNav({ query: next, cause, instant })
  }
  // A changed filter starts again from the first page.
  const refine = (edit: Partial<Query>) => go({ ...edit, page: 1 }, { cause: 'filter' })

  useEffect(() => {
    // Back and Forward go by the results (returnTo), not by the page's height.
    window.history.scrollRestoration = 'manual'
    const back = () => {
      // Another page than this, a project's or one a search was left on, is
      // App's to show.
      if (arrive() || projectNumber(window.location.pathname)) return
      setNav(toUrl('back'))
    }
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [])

  // Arriving from a project page, which titles the tab after the project.
  useEffect(() => {
    document.title = SITE
  }, [])

  // The search box stays in view, so a new search or page can start deep in
  // the old list; show the new list from its top. The weaker matches, shown or
  // left out, change only what follows the matches, so the page stays put.
  const shownUrl = view?.url
  const shownList = view ? listUrl(view.query) : undefined
  useLayoutEffect(() => {
    if (shownList !== undefined && !listOpen.current) window.scrollTo(0, 0)
  }, [shownList])
  // A list the visitor returned to is shown from where they left it.
  const { kept } = nav
  useLayoutEffect(() => {
    if (kept && !listOpen.current) returnTo(kept.place)
  }, [kept])

  // The feedback question, once it is put, and how many results come before it.
  const results = view?.results ?? null
  const [asking, changeAsking] = useAsk(view !== null && view.total > 0 && q.trim() !== '', view?.seq ?? 0, kept?.asking)
  useLayoutEffect(() => {
    show(answered && { answer: answered, asking })
    return () => show(null)
  }, [answered, asking])
  const askAt = asking && asking.state !== 'closed' && results ? Math.min(asking.slot, results.length) : -1
  // Shows the weaker matches too, or leaves them out again, on the page the
  // visitor is on, or on the next if the matches fill this one, as nothing
  // would seem to come of it here.
  const showWeaker = (all: boolean) => {
    const full = all && view !== null && view.total > 0 && view.total === page * PAGE
    go({ all, page: full ? page + 1 : page }, { cause: 'weaker', push: true })
  }

  const length = q.trim().length
  const toggled = (id: string) => (disciplines.includes(id) ? disciplines.filter((d) => d !== id) : [...disciplines, id])
  // Chooses or drops a source, keeping the order the filters are in.
  const onSource = (s: Source) => refine({ sources: SOURCES.map(([v]) => v).filter((v) => sources.includes(v) !== (v === s)) })
  // A tag's filter: its source alone and its year alone (its years, for a
  // tag of several), or neither if the search is filtered to just that
  // already.
  const tagged = (s: Source, year: number, last = year) =>
    sources.length === 1 && sources[0] === s && from === String(year) && to === String(last)
  const tag = (s: Source, year: number, last = year) =>
    tagged(s, year, last) ? { sources: [], from: '', to: '' } : { sources: [s], from: String(year), to: String(last) }
  const filter = {
    chosen: disciplines,
    href: (id: string) => searchUrl({ ...query, disciplines: toggled(id) }, 1),
    toggle: (id: string) => refine({ disciplines: toggled(id) }),
    tagged,
    tagHref: (s: Source, year: number, last?: number) => searchUrl({ ...query, ...tag(s, year, last) }, 1),
    tagToggle: (s: Source, year: number, last?: number) => refine(tag(s, year, last)),
  }

  return (
    <div className={beside ? 'page wide' : 'page'}>
      <div className="bar">
        <Header tagline={!beside} feedback={!beside || apart} />
        <div className="controls">
          <SearchBox
            value={q}
            onChange={(value, filled) => go(fresh(value), filled ? { cause: filled } : { cause: 'type', instant: false })}
            loading={loading}
            waiting={nav.cause === 'load' && !(view && !first) && !trouble}
            autoFocus={!kept}
          />
        </div>
      </div>
      <div className="body">
        {beside ? (
          <Sidebar query={query} counts={view?.counts} onSource={onSource} onChange={refine}>
            {!apart && <Feedback />}
          </Sidebar>
        ) : (
          <div>
            <div className="filters">
              <Sources chosen={sources} onToggle={onSource} />
              <Years from={from} to={to} onChange={refine} />
            </div>
            <Disciplines
              offered={view?.disciplines ?? []}
              browsing={view?.browsing ?? true}
              counts={view?.counts.disciplines ?? {}}
              chosen={disciplines}
              onChange={(value) => refine({ disciplines: value })}
              onOpen={onListOpen}
            />
          </div>
        )}
        <main>
          {length > MAX_QUERY && (
            <p className="notice">
              Only the first {MAX_QUERY.toLocaleString('en-US')} characters of a search are used. This one is{' '}
              {length.toLocaleString('en-US')}.
            </p>
          )}
          <TroubleNotice trouble={trouble} onAgain={() => setNav({ ...nav, instant: true })} />
          {view && !trouble && (
            <Tally
              view={view}
              onMatched={(q) => go(fresh(q), { cause: 'spelling', push: true })}
              onTyped={() => go({ verbatim: true, page: 1 }, { cause: 'verbatim', push: true })}
              onWeaker={showWeaker}
              onSort={(sort) => go({ sort, page: 1 }, { cause: 'sort' })}
            />
          )}
          {view && view.query.sources.length === 1 && view.offset === 0 && <Program source={view.query.sources[0]} />}
          <Quotes.Provider value={view?.quotes ?? null}>
            <Filter.Provider value={filter}>
              <NameSearch.Provider value={(name: string) => go(fresh(name), { cause: 'name', push: true })}>
                <Opened.Provider value={answered?.opened ?? null}>
                  {view?.results.flatMap((p, i) => [
                    <Part key={`part ${i}`} view={view} i={i} />,
                    i === askAt && <Ask key="ask" asking={asking!} onChange={changeAsking} />,
                    (!first || first.has(p.id)) && (
                      <Result key={p.id} project={p} named={p.named} place={{ on: 'search', seq: view.seq, rank: view.offset + i + 1 }} />
                    ),
                    first && i === FEW - 1 && <div key="rest" className="rest" />,
                  ])}
                  {results && askAt === results.length && <Ask key="ask" asking={asking!} onChange={changeAsking} />}
                </Opened.Provider>
              </NameSearch.Provider>
            </Filter.Provider>
          </Quotes.Provider>
          {view && !trouble && <End view={view} onWeaker={showWeaker} />}
          {view && view.pages > 1 && (
            <Pager
              page={page}
              pages={view.pages}
              strong={view.strong}
              href={(n) => searchUrl(query, n)}
              onGo={(n) => go({ page: n }, { cause: 'page', push: true })}
              onNear={() => {
                // Not while another search is on its way, which may have no such page.
                if (page < view.pages && shownUrl === searchUrl(query, page)) askAhead({ ...query, page: page + 1 })
              }}
            />
          )}
        </main>
        <Footer />
      </div>
    </div>
  )
}
