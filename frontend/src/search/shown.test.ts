import { expect, test } from 'vitest'
import type { SearchResponse, SearchResult } from '../api/types.ts'
import type { Query } from './query.ts'
import { corrected, countLine, firstFew, part, reading, shown } from './shown.ts'

const query: Query = { q: 'sleep', sources: [], from: '', to: '', disciplines: [], page: 1, all: false, sort: 'relevance', verbatim: false }
const response: SearchResponse = { results: [], total: 0, weaker: 0, disciplines: [], counts: { sources: {}, disciplines: {} }, filed: null, read: [] }
const view = (q: Partial<Query>, r: Partial<SearchResponse>) => shown({ query: { ...query, ...q }, seq: 1, url: '' }, { ...response, ...r })

test('the weaker matches count apart from the matches only once asked for', () => {
  const left = view({}, { total: 40, weaker: 25 })
  expect([left.total, left.after, left.pages]).toEqual([40, false, 2])
  const asked = view({ all: true }, { total: 65, weaker: 25 })
  expect([asked.total, asked.after, asked.pages]).toEqual([40, true, 3])
})

test('the last page with a match is marked only where weaker matches follow', () => {
  const strong = (q: Partial<Query>, total: number, weaker: number) => view(q, { total, weaker }).strong
  expect(strong({ all: true }, 65, 25)).toBe(2)
  expect(strong({ all: true }, 85, 25)).toBe(2)
  expect(strong({}, 40, 25)).toBeNull()
  expect(strong({ all: true }, 40, 0)).toBeNull()
  expect(strong({ all: true }, 25, 25)).toBeNull()
})

test('the count says what the search found', () => {
  expect(countLine(view({}, { total: 1 }), 7821)).toBe('1 result')
  expect(countLine(view({ q: '' }, { total: 1204 }), 7821)).toBe('1,204 projects')
  expect(countLine(view({ all: true }, { total: 32, weaker: 30 }), 7821)).toBe('2 results and 30 weaker matches')
  expect(countLine(view({ all: true }, { total: 1, weaker: 1 }), 7821)).toBe('1 weaker match')
  expect(countLine(view({}, { total: 0, weaker: 30 }), 7821)).toBeNull()
})

test('the whole index is counted to the hundred, and nothing else is', () => {
  expect(countLine(view({ q: '' }, { total: 7821 }), 7821)).toBe('7,800 projects')
  expect(countLine(view({ q: '', disciplines: ['a'] }, { total: 7820 }), 7821)).toBe('7,820 projects')
  expect(countLine(view({}, { total: 7821 }), 7821)).toBe('7,821 results')
  // Vite's server doesn't say how many projects there are.
  expect(countLine(view({ q: '' }, { total: 7821 }), NaN)).toBe('7,821 projects')
})

test('a word that only finishes the one typed is not a reading of it', () => {
  const read = [
    { typed: 'evanst', as: 'evanston' },
    { typed: 'neuroscence', as: 'neuroscience' },
  ]
  const v = view({ q: 'evanst neuroscence' }, { total: 3, read })
  expect(v.read.words).toEqual([read[1]])
  expect(reading(v)).toBe('for')
  expect(reading(view({ q: 'neuroscence', verbatim: true }, { read }))).toBe('mean')
  expect(reading(view({}, { total: 3 }))).toBeNull()
})

test('the query as read keeps what the visitor typed around each word it matched', () => {
  const { pieces, q } = corrected({ q: 'Neuroscence, "sleep"', words: [{ typed: 'neuroscence', as: 'neuroscience' }] })
  expect(q).toBe('neuroscience, "sleep"')
  expect(pieces.filter(([, as]) => as)).toEqual([['Neuroscence', 'neuroscience']])
})

test('the quoted phrases are those of the query the results answer', () => {
  expect(view({ q: 'the "sleep cycle"' }, {}).quotes?.test('a sleep cycle')).toBe(true)
  expect(view({}, {}).quotes).toBeNull()
})

test('the parts are headed where they start, and at the top of each page', () => {
  const filed = { of: 2, all: 35, any: 20 }
  const first = view({ disciplines: ['a', 'b'] }, { total: 55, filed })
  expect(part(first, 0)).toEqual({ label: 'Filed under both', count: 35 })
  expect(part(first, 1)).toBeNull()
  const second = view({ disciplines: ['a', 'b'], page: 2 }, { total: 55, filed })
  expect(part(second, 0)).toEqual({ label: 'Filed under both', count: 35 })
  expect(part(second, 5)).toEqual({ label: 'Filed under either', count: 20 })
  const three = view({ all: true }, { total: 50, weaker: 20, filed: { of: 3, all: 0, any: 30 } })
  expect(part(three, 0)).toEqual({ label: 'Filed under any', count: 30 })
  expect(part(three, 29)).toBeNull()
  const weaker = view({ all: true, page: 2 }, { total: 50, weaker: 20, filed: { of: 3, all: 0, any: 30 } })
  expect(part(weaker, 0)).toEqual({ label: 'Weaker matches', count: 20 })
})

test('the first few of a page are drawn before the rest, with what stays from the page before', () => {
  const page = (...ids: string[]) => ids.map((id) => ({ id })) as SearchResult[]
  const long = page('a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i')
  expect([...firstFew(long)!]).toEqual(['a', 'b', 'c', 'd', 'e', 'f'])
  expect(firstFew(long, page('h', 'x', 'a'))!.has('h')).toBe(true)
  expect(firstFew(long.slice(0, 6))).toBeNull()
  expect(firstFew(long, long.slice(5))).toBeNull()
})
