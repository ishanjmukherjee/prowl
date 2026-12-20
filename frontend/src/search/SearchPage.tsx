import { useCallback, useEffect, useRef, useState } from 'react'
import { failure, get } from '../api/request.ts'
import { type SearchResponse, type SearchResult } from '../api/types.ts'
import { feedbackForm } from '../feedback/answers.ts'
import { Ask } from '../feedback/Ask.tsx'
import { useAsk } from '../feedback/asking.ts'
import { Footer, Header, SITE } from '../layout.tsx'
import { FIRST_YEAR, LAST_YEAR, type Source, SOURCES } from '../project.ts'
import { Filter, NameSearch, Quotes } from '../result/context.ts'
import { Result } from '../result/Result.tsx'
import { type Cause, nextSeq, onScreen } from '../telemetry.ts'
import { counted, quotePattern } from '../text.ts'
import { Disciplines } from './Disciplines.tsx'
import { Pager } from './Pager.tsx'
import { MAX_QUERY, PAGE, type Query, readUrl, searchUrl, type Sort, SORTS } from './query.ts'
import { type Filled, SearchBox } from './SearchBox.tsx'
import { YearSelect } from './YearSelect.tsx'

// With two choices of discipline or more, the results come in two parts:
// the projects filed under all of them, then the rest (see parts in
// backend/search.py). The search says how many choices there were and how
// many projects each part holds.
type Filed = { of: number; all: number; any: number }

const DEBOUNCE_MS = 200

export function SearchPage({ arrival }: { arrival: Cause }) {
  const [query, setQuery] = useState(readUrl)
  const { q, sources, from, to, disciplines, page, all, sort, verbatim } = query
  const [results, setResults] = useState<SearchResult[] | null>(null)
  // The disciplines the shown results' search offers, those none of its
  // results are in, and whether it had no query.
  const [offered, setOffered] = useState<{ ids: string[]; empty: string[]; browsing: boolean }>({
    ids: [],
    empty: [],
    browsing: true,
  })
  // Whether the list of every discipline is open. New results then leave the
  // page where it is, so the list does not move while it is chosen from.
  const listOpen = useRef(false)
  const onListOpen = useCallback((open: boolean) => {
    listOpen.current = open
  }, [])
  // The search the shown results answer: its number, and how many results
  // rank above the first shown.
  const [listed, setListed] = useState({ seq: 0, offset: 0 })
  // How many projects the search matches, and how many more it ranks as
  // weaker matches, and whether those follow the matches on the pages.
  const [total, setTotal] = useState(0)
  const [weaker, setWeaker] = useState(0)
  const [after, setAfter] = useState(false)
  const [filed, setFiled] = useState<Filed | null>(null)
  // The words of the query that no project uses and the search matched as
  // another word, or would have, had it not been asked for them as typed.
  // One that only finishes the word typed is not among them: results come
  // as a visitor types, and a search that reads "evanst" as "evanston" has
  // done what they expect.
  const [read, setRead] = useState<{ q: string; words: { typed: string; as: string }[] }>({ q: '', words: [] })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  // The quoted phrases of the query the shown results are for, not of one
  // still being typed.
  const [quotes, setQuotes] = useState<RegExp | null>(null)
  // The query string the shown results belong to.
  const shown = useRef('')
  // Set when the next search should skip the debounce: the page's first load,
  // and moves between pages, which are not typed.
  const instant = useRef(true)
  // Why the next search is sent, for the query log.
  const cause = useRef<Cause>(arrival)

  // A changed query or filter starts again from the first page. A changed
  // query leaves out the weaker matches again.
  function change(edit: Partial<Omit<Query, 'page'>>) {
    cause.current = 'q' in edit ? 'type' : 'filter'
    setQuery((s) => ({ ...s, ...('q' in edit && { all: false, verbatim: false }), ...edit, page: 1 }))
  }

  // A completed name or a taken example is searched at once, as it was not
  // typed.
  function complete(q: string, how: Filled) {
    instant.current = true
    cause.current = how
    setQuery((s) => ({ ...s, q, page: 1, all: false, verbatim: false }))
  }

  // Shows the weaker matches too, or leaves them out again, on the page the
  // visitor is on, as its own history entry.
  function showWeaker(all: boolean) {
    const next = { ...query, all }
    window.history.pushState(null, '', searchUrl(next, page))
    instant.current = true
    cause.current = 'weaker'
    setQuery(next)
  }

  // Puts the results in another order, from the first page. The order lasts
  // over new queries, as the filters do.
  function sortBy(next: Sort) {
    instant.current = true
    cause.current = 'sort'
    setQuery((s) => ({ ...s, sort: next, page: 1 }))
  }

  function setPage(n: number) {
    instant.current = true
    cause.current = 'page'
    setQuery((s) => ({ ...s, page: n }))
  }

  // Each page of results is its own history entry, so Back returns to the
  // page before.
  function goTo(n: number) {
    window.history.pushState(null, '', searchUrl(query, n))
    setPage(n)
  }

  // The query with every word as typed, where the search matched another
  // for one, as its own history entry.
  function searchTyped() {
    const next = { ...query, verbatim: true, page: 1 }
    window.history.pushState(null, '', searchUrl(next, 1))
    instant.current = true
    cause.current = 'verbatim'
    setQuery(next)
  }

  // A query with the words the search matched put in place of the
  // visitor's, as its own history entry: the search then reads the whole
  // query, and not only its words, as spelled right.
  function searchMatched(q: string) {
    const next = { ...query, q, page: 1, all: false, verbatim: false }
    window.history.pushState(null, '', searchUrl(next, 1))
    instant.current = true
    cause.current = 'spelling'
    setQuery(next)
  }

  // A name clicked on a result is searched for as if typed, the filters
  // kept, as its own history entry so that Back returns to the search before.
  function searchName(name: string) {
    const next = { ...query, q: name, page: 1, all: false, verbatim: false }
    window.history.pushState(null, '', searchUrl(next, 1))
    instant.current = true
    cause.current = 'name'
    setQuery(next)
  }

  useEffect(() => {
    const back = () => {
      instant.current = true
      cause.current = 'back'
      setQuery(readUrl())
    }
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [])

  // Arriving from a project page, which titles the tab after the project.
  useEffect(() => {
    document.title = SITE
  }, [])

  useEffect(() => {
    const url = searchUrl({ q, sources, from, to, disciplines, page, all, sort, verbatim }, page)
    window.history.replaceState(null, '', url)
    const params = new URLSearchParams(url.startsWith('?') ? url : '')
    // The URL keeps the whole query; the search uses only its start.
    const used = q.trim().slice(0, MAX_QUERY)
    if (used) params.set('q', used)
    params.delete('page')
    params.set('n', String(PAGE))
    params.set('offset', String((page - 1) * PAGE))

    const controller = new AbortController()
    const timer = setTimeout(
      async () => {
        setLoading(true)
        try {
          const seq = nextSeq()
          const sent: Record<string, string> = { 'X-Seq': String(seq), 'X-Cause': cause.current }
          if (onScreen.seq !== null) sent['X-Shown'] = String(onScreen.seq)
          const resp = await get(`/api/search?${params}`, controller.signal, sent)
          if (!resp.ok) throw new Error(`/api/search returned ${resp.status}`)
          const data: SearchResponse = await resp.json()
          // A page past the last, as from a link made when there were more
          // results or fewer to a page, shows the last page instead. The
          // search reruns for it and replaces this URL with its own.
          if (data.results.length === 0 && data.total > 0) {
            setPage(Math.ceil(data.total / PAGE))
            return
          }
          // The search box stays in view, so a new search or page can
          // start deep in the old list; show the new list from its top.
          if (shown.current !== url && !listOpen.current) window.scrollTo(0, 0)
          shown.current = url
          onScreen.seq = seq
          setListed({ seq, offset: (page - 1) * PAGE })
          setResults(data.results)
          setOffered({ ids: data.disciplines, empty: data.empty, browsing: !used })
          setQuotes(quotePattern(used))
          setTotal(all ? data.total - (data.weaker ?? 0) : data.total)
          setWeaker(data.weaker ?? 0)
          setAfter(all && (data.weaker ?? 0) > 0)
          setFiled(data.filed ?? null)
          setRead({ q: used, words: data.read.filter((r) => !r.as.startsWith(r.typed)) })
          setError('')
        } catch (e) {
          if (controller.signal.aborted) return
          setError(failure(e))
        }
        setLoading(false)
      },
      instant.current ? 0 : DEBOUNCE_MS,
    )
    instant.current = false
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [q, sources, from, to, disciplines, page, all, sort, verbatim])

  // The heading over the result at i on this page, if it is the first of its
  // part or of the page. The weaker matches are a part of their own, after
  // those of the disciplines chosen.
  function part(i: number) {
    const at = listed.offset + i
    if (after && at >= total) {
      if (i > 0 && at !== total) return null
      return (
        <h2 key="part weaker" className="tier">
          Weaker matches <span>{weaker.toLocaleString('en-US')}</span>
        </h2>
      )
    }
    if (!filed) return null
    if (i > 0 && at !== filed.all) return null
    const every = at < filed.all
    const name = filed.of === 2 ? (every ? 'both' : 'either') : every ? `all ${filed.of}` : 'any'
    return (
      <h2 key={every ? 'part all' : 'part any'} className="tier">
        Filed under {name} <span>{(every ? filed.all : filed.any).toLocaleString('en-US')}</span>
      </h2>
    )
  }

  // The feedback question, once it is put, and how many results come before it.
  const [asking, changeAsking] = useAsk(results !== null && total > 0 && q.trim() !== '', listed.seq)
  const askAt = asking && asking.state !== 'closed' && results ? Math.min(asking.slot, results.length) : -1
  const pages = Math.ceil((total + (after ? weaker : 0)) / PAGE)
  // What the search matched for the words it took as another, and the way
  // to each reading from the other, as a search engine's "Showing results
  // for" and "Did you mean" are. It is said beside the count, where it
  // moves nothing as the visitor types.
  // The query as the search took it, as Google gives its own: whole, each
  // word it matched in place of the visitor's slanted and heavier, so that
  // the eye finds what differs. The query is the one the results on screen
  // answer, not one still being typed.
  const taken = new Map(read.words.map((r) => [r.typed, r.as]))
  const pieces = read.q.split(/([\p{L}\p{N}_]+)/u).map((w) => [w, taken.get(w.normalize('NFKC').toLowerCase())])
  const matched = (
    <button onClick={() => searchMatched(pieces.map(([w, as]) => as ?? w).join(''))}>
      {pieces.map(([w, as], i) => (as ? <em key={i}>{as}</em> : w))}
    </button>
  )
  // After a count; stop says whether more follows it in the sentence's place.
  function reading(stop: boolean) {
    if (read.words.length === 0) return stop ? '.' : ''
    if (verbatim) return <>. Did you mean {matched}?</>
    return (
      <>
        {' '}
        for {matched}
        {stop && '.'}
      </>
    )
  }
  const instead = read.words.length > 0 && !verbatim && (
    <span className="instead">
      Search instead for <button onClick={searchTyped}>{read.q}</button>
    </span>
  )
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
    toggle: (id: string) => change({ disciplines: toggled(id) }),
    tagged,
    tagHref: (s: Source, year: number, last?: number) => searchUrl({ ...query, ...tag(s, year, last) }, 1),
    tagToggle: (s: Source, year: number, last?: number) => change(tag(s, year, last)),
  }

  return (
    <div className="page">
      <Header lede />

      <div className="controls">
        <SearchBox
          value={q}
          onChange={(value, filled) => (filled ? complete(value, filled) : change({ q: value }))}
          loading={loading}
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
                onClick={() => change({ sources: switched(value) })}
              >
                {label}
              </button>
            )
          })}
        </div>
        <div className="years" role="group" aria-label="Years">
          <YearSelect value={from} onChange={(value) => change({ from: value })} label="From year" unset={FIRST_YEAR} />
          <span>to</span>
          <YearSelect value={to} onChange={(value) => change({ to: value })} label="To year" unset={LAST_YEAR} />
        </div>
      </div>

      <Disciplines
        offered={offered.ids}
        browsing={offered.browsing}
        empty={offered.empty}
        chosen={disciplines}
        onChange={(value) => change({ disciplines: value })}
        onOpen={onListOpen}
      />

      <main>
        {length > MAX_QUERY && (
          <p className="notice">
            Only the first {MAX_QUERY.toLocaleString('en-US')} characters of a search are used. This one is{' '}
            {length.toLocaleString('en-US')}.
          </p>
        )}
        {error && <p className="notice error">{error}</p>}
        {results !== null && !error && read.words.length > 0 && total === 0 && !after && (
          <p className="notice">
            {verbatim ? <>Did you mean {matched}?</> : <>Searched for {matched}</>}
            {instead}
          </p>
        )}
        {results !== null && !error && (total > 0 || after) && (
          <div className="tally">
            <p className="notice">
              {after ? (
                <>
                  {total > 0 && `${counted(total, offered.browsing ? 'project' : 'result')} and `}
                  {counted(weaker, 'weaker match', 'weaker matches')}
                  {reading(true)} <button onClick={() => showWeaker(false)}>Leave them out</button>
                  {instead}
                </>
              ) : (
                <>
                  {counted(total, offered.browsing ? 'project' : 'result')}
                  {reading(false)}
                  {instead}
                </>
              )}
            </p>
            {!offered.browsing && (
              <div className="sort" role="group" aria-label="Order of results">
                {SORTS.map(([value, label]) => (
                  <button key={value} aria-pressed={sort === value} onClick={() => sort !== value && sortBy(value)}>
                    {label}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
        {results !== null && total === 0 && weaker === 0 && !error && (
          <p className="notice">
            No projects match. Try different words or widen the filters, or{' '}
            <button onClick={() => feedbackForm.open('no')}>tell us what you were looking for</button>.
          </p>
        )}
        {results !== null && total === 0 && weaker > 0 && !after && !error && (
          <p className="notice">
            No projects match well. Try different words or widen the filters,{' '}
            <button onClick={() => showWeaker(true)}>show the {weaker.toLocaleString('en-US')} weaker matches</button>,
            or <button onClick={() => feedbackForm.open('no')}>tell us what you were looking for</button>.
          </p>
        )}
        {results !== null && filed && filed.all === 0 && filed.any > 0 && listed.offset === 0 && (
          <p className="notice">No projects are filed under {filed.of === 2 ? 'both' : `all ${filed.of}`}.</p>
        )}
        <Quotes.Provider value={quotes}>
          <Filter.Provider value={filter}>
            <NameSearch.Provider value={searchName}>
              {results?.flatMap((p, i) => [
                part(i),
                i === askAt && <Ask key="ask" asking={asking!} onChange={changeAsking} />,
                <Result key={p.id} project={p} named={p.named} place={{ on: 'search', seq: listed.seq, rank: listed.offset + i + 1 }} />,
              ])}
              {results && askAt === results.length && <Ask key="ask" asking={asking!} onChange={changeAsking} />}
            </NameSearch.Provider>
          </Filter.Provider>
        </Quotes.Provider>
        {results !== null && total > 0 && page >= pages && weaker > 0 && !after && !error && (
          <p className="notice">
            That is every project likely to match.{' '}
            <button onClick={() => showWeaker(true)}>Show {weaker.toLocaleString('en-US')} weaker matches</button>
          </p>
        )}
        {pages > 1 && <Pager page={page} pages={pages} href={(n) => searchUrl(query, n)} onGo={goTo} />}
      </main>
      <Footer />
    </div>
  )
}
