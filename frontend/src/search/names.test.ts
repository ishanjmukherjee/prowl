import { beforeEach, expect, test, vi } from 'vitest'

// Names as /api/names gives them, spread among enough others that they are
// prepared in different slices.
const filler = Array.from({ length: 6000 }, (_, i): [string, number | null, boolean] => [`Zz${i} Qq${i}`, null, true])
const NAMES: [string, number | null, boolean][] = [
  ['David Uttal', null, true],
  ['Ashley Richard', 4, true],
  ['Richard Ashley', 5, true],
  ['Young Adelaide', null, false],
  ...filler.slice(0, 3000),
  ['Ashley Mills', 4, true],
  ['Christopher Luey', 10, true],
  ['Welteroth Liana', 6, true],
  ['Gerber Jessica', 5, true],
  ['Elizabeth Gerber', null, true],
  ...filler.slice(3000),
  ["Thomas O'Halloran", 4, true],
  ['Miléna DeGuere', 5, true],
  ['Sarah Van Wart', 5, true],
  ['Engeln-Maddox Renee', 6, true],
]

// names.ts anew, as on a page just opened.
let page: typeof import('./names.ts')
beforeEach(async () => {
  vi.resetModules()
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => Response.json({ names: NAMES })),
  )
  page = await import('./names.ts')
})

test('the names are asked for once, at a low priority', async () => {
  await Promise.all([page.fetchNames(), page.loadNames()])
  expect(vi.mocked(fetch).mock.calls).toEqual([['/api/names', { priority: 'low' }]])
})

test.each([
  ['david u', 'ttal'],
  ['Work by david utt', 'al'],
  ['welteroth', ' Liana'],
  ['the welter', 'oth Liana'],
  ['welte', null],
  ['ashl', 'ey Richard'],
  ['ashley m', 'ills'],
  ['Richard Ashley m', null],
  ['richard ashley', null],
  ['young a', null],
  ['elizabeth gerber', null],
  ['Elizabeth Gerbe', 'r'],
  ['sleep and gerbe', 'r Jessica'],
  ['uttal gerbe', null],
  ['thomas ohal', 'loran'],
  ['thomas o’hal', 'loran'],
  ['milena d', 'eGuere'],
  ['Miléna', ' DeGuere'],
  ['sarah van w', 'art'],
  ['engeln maddox r', 'enee'],
  ['"david u', null],
  ['david u ', null],
  ['zz4500 q', 'q4500'],
])('%s is completed with %s', async (typed, rest) => {
  const names = await page.loadNames()
  expect(page.completion(typed, names!)?.rest ?? null).toBe(rest)
})

test('the page gets turns while the names are prepared', async () => {
  let turns = 0
  const other = setInterval(() => turns++)
  await page.loadNames()
  clearInterval(other)
  expect(turns).toBeGreaterThan(1)
})

test('names downloaded early are not downloaded again', async () => {
  await page.fetchNames()
  await page.loadNames()
  await page.loadNames()
  expect(fetch).toHaveBeenCalledTimes(1)
})

test('a failed download is tried again', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.mocked(fetch).mockRejectedValueOnce(new TypeError('Failed to fetch'))
  expect(await page.loadNames()).toBeNull()
  vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status: 503 }))
  expect(await page.loadNames()).toBeNull()
  expect(await page.loadNames()).not.toBeNull()
})
