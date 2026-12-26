import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Ask } from '../feedback/Ask.tsx'
import { useAsk } from '../feedback/asking.ts'
import { arrive, push as pushEntry, returned, returnTo } from '../kept.ts'
import { Footer, Header, SITE } from '../layout.tsx'
import { FIRST_YEAR, LAST_YEAR, projectNumber, type Source, SOURCES } from '../project.ts'
import { Filter, NameSearch, Opened, Quotes } from '../result/context.ts'
import { Result } from '../result/Result.tsx'
import { type Cause } from '../telemetry.ts'
import { TroubleNotice } from '../TroubleNotice.tsx'
import { askAhead, whenAimedAt } from './ahead.ts'
import { Disciplines } from './Disciplines.tsx'
import { Pager } from './Pager.tsx'
import { MAX_QUERY, type Query, readUrl, searchUrl } from './query.ts'
import { SearchBox } from './SearchBox.tsx'
import { End, Part, Tally } from './Tally.tsx'
import { type Nav, useSearch } from './useSearch.ts'
import { YearSelect } from './YearSelect.tsx'

// A new query starts from the first page, and leaves out the weaker matches
// and its words as typed again.
const fresh = (q: string) => ({ q, page: 1, all: false, verbatim: false })

// The move to the search in the page's URL, as the page opens or on Back and
// Forward.
function toUrl(cause: Cause): Nav {
  arrive()
  const query = readUrl()
  return { query, cause, instant: true, kept: returned(searchUrl(query, query.page)) }
}

export function SearchPage({ arrival }: { arrival: Cause }) {
  const [nav, setNav] = useState(() => toUrl(arrival))
  const { query } = nav
  const { q, sources, from, to, disciplines, page } = query
  const { view, opened, loading, trouble } = useSearch(nav, (last) =>
    setNav({ query: { ...query, page: last }, cause: 'page', instant: true }),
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
  // Asks ahead for a move the visitor seems about to make, but not while
  // another search is on its way, which goes first and may not lead there.
  const foresee = (edit: Partial<Query>) => {
    if (view?.url === searchUrl(query, page)) askAhead({ ...query, ...edit })
  }
  // What a button is given to make a move.
  const makes = (edit: Partial<Query>, how: Parameters<typeof go>[1]) => ({ onClick: () => go(edit, how), ...whenAimedAt(() => foresee(edit)) })
  // The links among the results and the pages, whose clicks search in place,
  // are foreseen only as a mouse presses them: it passes over many of them,
  // and a finger put down on one is mostly there to scroll.
  function onPress(e: React.PointerEvent) {
    const link = (e.target as Element).closest<HTMLAnchorElement>('a.name, a.tag, .filed a, .pager a')
    if (!link || e.pointerType !== 'mouse' || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    const to = readUrl(link)
    foresee(link.matches('.name') ? fresh(to.q) : to)
  }
  // A changed filter starts again from the first page.
  const refine = (edit: Partial<Query>) => go({ ...edit, page: 1 }, { cause: 'filter' })
  const refines = (edit: Partial<Query>) => makes({ ...edit, page: 1 }, { cause: 'filter' })

  useEffect(() => {
    // Back and Forward go by the results (returnTo), not by the page's height.
    window.history.scrollRestoration = 'manual'
    const back = () => {
      // On a project's address, App shows its page instead.
      if (!projectNumber(window.location.pathname)) setNav(toUrl('back'))
    }
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [])

  // Arriving from a project page, which titles the tab after the project.
  useEffect(() => {
    document.title = SITE
  }, [])

  // Whether the list of every discipline is open. New results then leave the
  // page where it is, so the list does not move while it is chosen from.
  const listOpen = useRef(false)
  const onListOpen = useCallback((open: boolean) => {
    listOpen.current = open
  }, [])
  // The search box stays in view, so a new search or page can start deep in
  // the old list; show the new list from its top.
  const shownUrl = view?.url
  useLayoutEffect(() => {
    if (shownUrl !== undefined && !listOpen.current) window.scrollTo(0, 0)
  }, [shownUrl])
  // A list the visitor returned to is shown from where they left it.
  const { kept } = nav
  useLayoutEffect(() => {
    if (kept && !listOpen.current) returnTo(kept.place)
  }, [kept])

  // The feedback question, once it is put, and how many results come before it.
  const results = view?.results ?? null
  const [asking, changeAsking] = useAsk(view !== null && view.total > 0 && q.trim() !== '', view?.seq ?? 0)
  const askAt = asking && asking.state !== 'closed' && results ? Math.min(asking.slot, results.length) : -1
  // Shows the weaker matches too, or leaves them out again, on the page the
  // visitor is on.
  const showsWeaker = (all: boolean) => makes({ all }, { cause: 'weaker', push: true })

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
          waiting={nav.cause === 'load' && !view && !trouble}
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
                {...refines({ sources: switched(value) })}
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
        changes={(value) => refines({ disciplines: value })}
        onOpen={onListOpen}
      />

      <main onPointerDown={onPress}>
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
            showsWeaker={showsWeaker}
            sorts={(sort) => makes({ sort, page: 1 }, { cause: 'sort' })}
          />
        )}
        <Quotes.Provider value={view?.quotes ?? null}>
          <Filter.Provider value={filter}>
            <NameSearch.Provider value={(name: string) => go(fresh(name), { cause: 'name', push: true })}>
              <Opened.Provider value={opened}>
                {view?.results.flatMap((p, i) => [
                  <Part key={`part ${i}`} view={view} i={i} />,
                  i === askAt && <Ask key="ask" asking={asking!} onChange={changeAsking} />,
                  <Result key={p.id} project={p} named={p.named} place={{ on: 'search', seq: view.seq, rank: view.offset + i + 1 }} />,
                ])}
                {results && askAt === results.length && <Ask key="ask" asking={asking!} onChange={changeAsking} />}
              </Opened.Provider>
            </NameSearch.Provider>
          </Filter.Provider>
        </Quotes.Provider>
        {view && !trouble && <End view={view} showsWeaker={showsWeaker} />}
        {view && view.pages > 1 && (
          <Pager
            page={page}
            pages={view.pages}
            href={(n) => searchUrl(query, n)}
            onGo={(n) => go({ page: n }, { cause: 'page', push: true })}
            onNear={() => page < view.pages && foresee({ page: page + 1 })}
          />
        )}
      </main>
      <Footer />
    </div>
  )
}
