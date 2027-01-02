import { AREA, areaSlug, choices, DISCIPLINE, MEMBERS } from '../disciplines.ts'
import { FIRST_YEAR, LAST_YEAR, type Source, SOURCES, YEARS } from '../project.ts'

export const MAX_QUERY = 2000 // the longest q the backend accepts; a longer query is cut to it
export const PAGE = 30

// A search: its query, filters and page of results, and whether it asks for
// the weaker matches too, the projects the query ranks that are unlikely to be
// relevant (see search.Index.relevance in the backend).
export type Query = {
  q: string
  sources: Source[]
  from: string
  to: string
  disciplines: string[]
  page: number
  all: boolean
  sort: Sort
  // Every word matched as typed, where the search would match another for one
  // no project uses. It lasts as long as the query does.
  verbatim: boolean
}

// The orders a query's results come in: best match first, the default, or
// newest first.
export type Sort = 'relevance' | 'recent'
export const SORTS: [Sort, string][] = [
  ['relevance', 'Best match'],
  ['recent', 'Newest'],
]

// The search in the page's URL. A value the controls can't show, as from an
// old or hand-edited link, is dropped rather than sent on to the backend.
export function readUrl(): Query {
  const p = new URLSearchParams(window.location.search)
  const sources = p.getAll('source')
  const year = (y: string | null) => (YEARS.some((v) => String(v) === y) ? y! : '')
  const page = Number.parseInt(p.get('page') ?? '')
  return {
    q: p.get('q') ?? '',
    sources: SOURCES.map(([s]) => s).filter((s) => sources.includes(s)),
    from: year(p.get('from')),
    to: year(p.get('to')),
    disciplines: [...new Set(p.getAll('discipline').flatMap((id) => (DISCIPLINE.has(id) ? [id] : (MEMBERS.get(AREA.get(id)!) ?? []))))],
    // A page so large its offset loses precision would be sent in exponent form.
    page: page >= 1 && Number.isSafeInteger(page * PAGE) ? page : 1,
    all: p.get('all') === '1',
    sort: p.get('sort') === 'recent' ? 'recent' : 'relevance',
    verbatim: p.get('verbatim') === '1',
  }
}

// The page's URL for a search at page n; page 1 is left out.
export function searchUrl(query: Query, n: number) {
  const qs = urlParams(query, n).toString()
  return qs ? `?${qs}` : window.location.pathname
}

// Names the results a page starts with, which are the same whether or not the
// weaker matches follow them.
export const listUrl = (query: Query) => searchUrl({ ...query, all: false }, query.page)

// The start of q the search uses; the URL keeps the whole of it.
export const usedQuery = (q: string) => q.trim().slice(0, MAX_QUERY)

// The parameters /api/site/search is sent for a query: the URL's, but with only
// the start of q, and the page as its offset.
export function apiParams(query: Query) {
  const params = urlParams(query, 1)
  const used = usedQuery(query.q)
  if (used) params.set('q', used)
  params.set('n', String(PAGE))
  params.set('offset', String((query.page - 1) * PAGE))
  return params
}
export const apiUrl = (query: Query) => `/api/site/search?${apiParams(query)}`

// A wholly chosen area is named once, by its own id, in place of each of its
// disciplines.
function urlParams({ q, sources, from, to, disciplines, all, sort, verbatim }: Query, n: number) {
  const params = new URLSearchParams()
  if (q.trim()) params.set('q', q.trim())
  if (all && q.trim()) params.set('all', '1')
  if (sort === 'recent' && q.trim()) params.set('sort', 'recent')
  if (verbatim && q.trim()) params.set('verbatim', '1')
  for (const s of sources) params.append('source', s)
  if (from) params.set('from', from)
  if (to) params.set('to', to)
  for (const c of choices(disciplines)) params.append('discipline', c.area ? areaSlug(c.area) : c.key)
  if (n > 1) params.set('page', String(n))
  return params
}

// The years chosen, as the menu that holds them says, or null for all of them.
export function yearsSaid(from: string, to: string) {
  const first = from || String(FIRST_YEAR)
  const last = to || String(LAST_YEAR)
  const open = [first === String(FIRST_YEAR), last === String(LAST_YEAR)]
  if (open[0] && open[1]) return null
  if (first === last) return first
  return open[1] ? `Since ${first}` : open[0] ? `Until ${last}` : `${first} to ${last}`
}
