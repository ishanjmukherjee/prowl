import type { Counts, Filed, Reading, SearchResponse, SearchResult } from '../api/types.ts'
import { counted, indexSize, quotePattern } from '../text.ts'
import { PAGE, type Query, usedQuery } from './query.ts'

// How many results are shown before the rest: they fill a window 1,400 px high
// however short they are.
export const FEW = 6

// A search as it was sent: its query, its number in the query log, and the
// page's URL for it.
export type Request = { query: Query; seq: number; url: string }

// A search's answer, and the abstracts and lists of fellows open in it.
export type Answer = { request: Request; response: SearchResponse; opened: Set<string> }

// What the page shows of a search's answer. Everything here describes the
// results on screen, not a query still being typed.
export type Shown = Request & {
  results: SearchResult[]
  // How many results rank above the first shown.
  offset: number
  // How many projects the search matches, and how many more it ranks as
  // weaker matches, and whether those follow the matches on the pages.
  total: number
  weaker: number
  after: boolean
  pages: number
  // The last page with a match on it, where weaker matches follow.
  strong: number | null
  filed: Filed | null
  // The query the search used, and the words of it that no project uses and
  // the search matched as another word, or would have, had it not been asked
  // for them as typed. One that only finishes the word typed is not among
  // them: results come as a visitor types, and a search that reads "evanst"
  // as "evanston" has done what they expect.
  read: { q: string; words: Reading[] }
  // The query's quoted phrases, which the results mark.
  quotes: RegExp | null
  // The disciplines the search offers, how many projects each filter would
  // leave, and whether it had no query.
  disciplines: string[]
  counts: Counts
  browsing: boolean
}

export function shown(request: Request, response: SearchResponse): Shown {
  const { query } = request
  const used = usedQuery(query.q)
  const { weaker } = response
  const after = query.all && weaker > 0
  const total = query.all ? response.total - weaker : response.total
  return {
    ...request,
    results: response.results,
    offset: (query.page - 1) * PAGE,
    total,
    weaker,
    after,
    pages: Math.ceil((total + (after ? weaker : 0)) / PAGE),
    strong: after && total > 0 ? Math.ceil(total / PAGE) : null,
    filed: response.filed,
    read: { q: used, words: response.read.filter((r) => !r.as.startsWith(r.typed)) },
    quotes: quotePattern(used),
    disciplines: response.disciplines,
    counts: response.counts,
    browsing: !used,
  }
}

// The results drawn before the rest, by id, where a page of them takes the place
// of what is on screen: the first few, and those on screen already, which stay
// as the visitor left them, open or with the focus. Null where that is all.
export function firstFew(results: SearchResult[], onPage: SearchResult[] = []) {
  const first = new Set([...results.slice(0, FEW), ...onPage].map((p) => p.id))
  return results.every((p) => first.has(p.id)) ? null : first
}

// The heading over the result at i on the page, if it is the first of its
// part or of the page. With two choices of discipline or more, the results
// come in two parts: the projects filed under all of them, then the rest
// (see parts in backend/search.py). The weaker matches are a part of their
// own, after those.
export function part({ offset, total, weaker, after, filed }: Shown, i: number) {
  const at = offset + i
  if (after && at >= total) {
    if (i > 0 && at !== total) return null
    return { label: 'Weaker matches', count: weaker }
  }
  if (!filed) return null
  if (i > 0 && at !== filed.all) return null
  const every = at < filed.all
  const name = filed.of === 2 ? (every ? 'both' : 'either') : every ? `all ${filed.of}` : 'any'
  return { label: `Filed under ${name}`, count: every ? filed.all : filed.any }
}

// The count over the results, or null where nothing matches well and the
// weaker matches aren't shown. Where the whole index is listed, of the size
// given, the count is the index's size, and is put as the header above it
// puts it.
export function countLine({ total, weaker, after, browsing }: Shown, projects: number) {
  if (total === 0 && !after) return null
  if (browsing && total === projects && projects >= 100) return `${indexSize(projects)} projects`
  const matches = counted(total, browsing ? 'project' : 'result')
  if (!after) return matches
  return `${total > 0 ? `${matches} and ` : ''}${counted(weaker, 'weaker match', 'weaker matches')}`
}

// How the search's reading of the query is put, as a search engine's
// "Showing results for" and "Did you mean" are: as what the results are
// for, as a question where the visitor asked for their words as typed, or
// not at all where it read every word as typed.
export function reading({ read, query }: Shown) {
  if (read.words.length === 0) return null
  return query.verbatim ? 'mean' : 'for'
}

// The query as the search took it, as Google gives its own: whole, in
// pieces each with the word the search matched in its place, if it did.
export function corrected(read: Shown['read']) {
  const taken = new Map(read.words.map((r) => [r.typed, r.as]))
  const pieces = read.q
    .split(/([\p{L}\p{N}_]+)/u)
    .map((w): [string, string | undefined] => [w, taken.get(w.normalize('NFKC').toLowerCase())])
  return { pieces, q: pieces.map(([w, as]) => as ?? w).join('') }
}
