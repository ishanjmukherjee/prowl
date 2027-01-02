import { expect, test } from 'vitest'
import { AREA, areaSlug, MEMBERS } from '../disciplines.ts'
import { apiParams, MAX_QUERY, type Query, yearsSaid } from './query.ts'

const query: Query = { q: '', sources: [], from: '', to: '', disciplines: [], page: 1, all: false, sort: 'relevance', verbatim: false }

test('a query is sent trimmed, with its page as an offset', () => {
  const params = apiParams({ ...query, q: '  sleep and memory ', page: 3, sort: 'recent', sources: ['expo', 'nurj'], from: '2015' })
  expect(params.toString()).toBe('q=sleep+and+memory&sort=recent&source=expo&source=nurj&from=2015&n=30&offset=60')
})

test('only the start of a long query is sent', () => {
  const long = 'a'.repeat(MAX_QUERY + 10)
  expect(apiParams({ ...query, q: long }).get('q')).toHaveLength(MAX_QUERY)
})

test('with no query, the order, weaker matches and words as typed are not sent', () => {
  expect(apiParams({ ...query, q: '  ', all: true, sort: 'recent', verbatim: true }).toString()).toBe('n=30&offset=0')
})

test('a wholly chosen area is sent as one discipline', () => {
  const [slug, area] = [...AREA][0]
  const params = apiParams({ ...query, disciplines: MEMBERS.get(area)! })
  expect(params.getAll('discipline')).toEqual([slug])
  expect(areaSlug(area)).toBe(slug)
})

test('the years chosen are said as a range, or by the one end that narrows', () => {
  expect(yearsSaid('', '')).toBeNull()
  expect(yearsSaid('1980', '2026')).toBeNull()
  expect(yearsSaid('2015', '2020')).toBe('2015 to 2020')
  expect(yearsSaid('2015', '')).toBe('Since 2015')
  expect(yearsSaid('', '2020')).toBe('Until 2020')
  expect(yearsSaid('2018', '2018')).toBe('2018')
  expect(yearsSaid('2026', '')).toBe('2026')
})
