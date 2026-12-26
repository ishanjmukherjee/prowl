import { useCallback, useEffect, useEffectEvent, useLayoutEffect, useRef, useState } from 'react'
import { Ask } from '../feedback/Ask.tsx'
import { useAsk } from '../feedback/asking.ts'
import { Footer, Header, SITE } from '../layout.tsx'
import { FIRST_YEAR, LAST_YEAR, type Source, SOURCES } from '../project.ts'
import { Filter, NameSearch, Quotes } from '../result/context.ts'
import { Result } from '../result/Result.tsx'
import { type Cause } from '../telemetry.ts'
import { TroubleNotice } from '../TroubleNotice.tsx'
import { Disciplines } from './Disciplines.tsx'
import { leftOnFrame } from './frame.ts'
import { Pager } from './Pager.tsx'
import { MAX_QUERY, type Query, readUrl, searchUrl } from './query.ts'
import { SearchBox } from './SearchBox.tsx'
import { FEW } from './shown.ts'
import { End, Part, Tally } from './Tally.tsx'
import { type Nav, useSearch } from './useSearch.ts'
import { YearSelect } from './YearSelect.tsx'

// A new query starts from the first page, and leaves out the weaker matches
// and its words as typed again.
const fresh = (q: string) => ({ q, page: 1, all: false, verbatim: false })

export function SearchPage({ arrival }: { arrival: Cause }) {
  const [nav, setNav] = useState<Nav>(() => ({ query: readUrl(), cause: arrival, instant: true }))
  const { query } = nav
  const { q, sources, from, to, disciplines, page } = query

  // Every move to another search, as typed, chosen or followed. One that is
  // not typed is searched at once, and one that is followed (a page, a name,
  // a reading of the query, the weaker matches) is its own history entry, so
  // that Back returns to the search before. Filters and the order last over
  // new queries.
  function go(edit: Partial<Query>, { cause, push = false, instant = true }: { cause: Cause; push?: boolean; instant?: boolean }) {
    const next = { ...query, ...edit }
    if (push) window.history.pushState(null, '', searchUrl(next, next.page))
    setNav({ query: next, cause, instant })
  }
  // A changed filter starts again from the first page.
  const refine = (edit: Partial<Query>) => go({ ...edit, page: 1 }, { cause: 'filter' })

  // Whether the list of every discipline is open. New results then leave the
  // page where it is, so the list does not move while it is chosen from.
  const listOpen = useRef(false)
  const onListOpen = useCallback((open: boolean) => {
    listOpen.current = open
  }, [])

  const { view, first, loading, trouble } = useSearch(
    nav,
    (last) => go({ page: last }, { cause: 'page' }),
    () => listOpen.current,
  )
  // Whether every result of the page is here.
  const whole = view !== null && !view.partial

  useEffect(() => {
    const back = () => setNav({ query: readUrl(), cause: 'back', instant: true })
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [])

  // What the visitor did on the page's frame before the app had come.
  const catchUp = useEffectEvent(() => {
    const { q: left, ...filters } = leftOnFrame(q)
    if (left !== undefined) go({ ...fresh(left), ...filters }, { cause: 'type', instant: false })
    else if (Object.keys(filters).length) refine(filters)
    window.pressed?.click()
    window.framed = window.pressed = window.newest = null
  })
  useEffect(() => {
    // It is the page that holds this, and only once the app has taken it over.
    // oxlint-disable-next-line react/set-state-in-effect
    if (window.framed) catchUp()
  }, [])

  // Arriving from a project page, which titles the tab after the project.
  useEffect(() => {
    document.title = SITE
  }, [])

  // The search box stays in view, so a new search or page can start deep in
  // the old list; show the new list from its top.
  const shownUrl = view?.url
  // Results the page came with may have been scrolled already.
  const topped = useRef(shownUrl)
  useLayoutEffect(() => {
    if (shownUrl === topped.current) return
    topped.current = shownUrl
    if (!listOpen.current) window.scrollTo(0, 0)
  }, [shownUrl])

  // The feedback question, once it is put, and how many results come before it.
  const results = view?.results ?? null
  const [asking, changeAsking] = useAsk(view !== null && view.total > 0 && q.trim() !== '', view?.seq ?? 0)
  const askAt = asking && asking.state !== 'closed' && results ? Math.min(asking.slot, results.length) : -1
  // Shows the weaker matches too, or leaves them out again, on the page the
  // visitor is on.
  const showWeaker = (all: boolean) => go({ all }, { cause: 'weaker', push: true })

  const length = q.trim().length
  const toggled = (id: string) => (disciplines.includes(id) ? disciplines.filter((d) => d !== id) : [...disciplines, id])
  // The sources with one chosen or dropped, in the order of their chips.
  const switched = (s: Source) => SOURCES.map(([v]) => v).filter((v) => sources.includes(v) !== (v === s))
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
    <div className="page">
      <Header lede />

      <div className="controls">
        <SearchBox
          value={q}
          onChange={(value, filled) => go(fresh(value), filled ? { cause: filled } : { cause: 'type', instant: false })}
          loading={loading}
          waiting={nav.cause === 'load' && !(whole && !first) && !trouble}
          autoFocus
        />
      </div>
      <div className="filters">
        <div className="sources" role="group" aria-label="Sources">
          {SOURCES.map(([value, label]) => {
            const on = sources.includes(value)
            return (
              <button
                key={value}
                className={on ? 'chip on' : 'chip'}
                aria-pressed={on}
                // The page's frame may have it switched on before the app comes (see catchUp).
                suppressHydrationWarning
                onClick={() => refine({ sources: switched(value) })}
              >
                {label}
              </button>
            )
          })}
        </div>
        <div className="years" role="group" aria-label="Years">
          <YearSelect value={from} onChange={(value) => refine({ from: value })} label="From year" unset={FIRST_YEAR} />
          <span>to</span>
          <YearSelect value={to} onChange={(value) => refine({ to: value })} label="To year" unset={LAST_YEAR} />
        </div>
      </div>

      <Disciplines
        offered={view?.disciplines ?? []}
        browsing={view?.browsing ?? true}
        empty={view?.empty ?? []}
        chosen={disciplines}
        onChange={(value) => refine({ disciplines: value })}
        onOpen={onListOpen}
      />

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
        <Quotes.Provider value={view?.quotes ?? null}>
          <Filter.Provider value={filter}>
            <NameSearch.Provider value={(name: string) => go(fresh(name), { cause: 'name', push: true })}>
              {view?.results.flatMap((p, i) => [
                <Part key={`part ${i}`} view={view} i={i} />,
                i === askAt && <Ask key="ask" asking={asking!} onChange={changeAsking} />,
                (!first || first.has(p.id)) && (
                  <Result key={p.id} project={p} named={p.named} place={{ on: 'search', seq: view.seq, rank: view.offset + i + 1 }} />
                ),
                first && i === FEW - 1 && <div key="rest" className="rest" />,
              ])}
              {results && askAt === results.length && <Ask key="ask" asking={asking!} onChange={changeAsking} />}
            </NameSearch.Provider>
          </Filter.Provider>
        </Quotes.Provider>
        {view && !trouble && <End view={view} onWeaker={showWeaker} />}
        {whole && view.pages > 1 && (
          <Pager
            page={page}
            pages={view.pages}
            href={(n) => searchUrl(query, n)}
            onGo={(n) => go({ page: n }, { cause: 'page', push: true })}
          />
        )}
      </main>
      {/* Not before there is something over it, which would push it away. */}
      {(whole || trouble) && <Footer />}
    </div>
  )
}
