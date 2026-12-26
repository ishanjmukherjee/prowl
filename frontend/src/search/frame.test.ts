import { afterEach, expect, test, vi } from 'vitest'
import { type SearchResponse } from '../api/types.ts'
import { AREAS, MEMBERS } from '../disciplines.ts'
import { arrival, latest, search } from '../draw.tsx'
import data from '../result/fixtures.json'
import { fixture } from '../result/fixtures.ts'
import { leftOnFrame } from './frame.ts'
import { MAX_QUERY, type Query, searchUrl } from './query.ts'

const PROJECTS = 7821
const NEWEST = Object.keys(data).map(fixture)
const script = search(PROJECTS, NEWEST)

// What the script in the HTML leaves on the page at an address: the HTML, what
// is in the search box, and the results it leaves the app. Nothing, where it
// leaves the page to the app.
function shown(params: string) {
  const box = { value: '', focus: () => {} }
  const root = { innerHTML: '', querySelector: () => box }
  const window: { location: URL; newest?: SearchResponse } = { location: new URL(`https://prowl.nu/${params}`) }
  const [, code] = script.match(/^<script>(.*)<\/script>$/s)!
  new Function('window', 'document', code)(window, { getElementById: () => root, querySelector: () => ({}) })
  return root.innerHTML ? { html: root.innerHTML, q: box.value, newest: window.newest } : null
}
// The page as the app draws it there, but for the query in the box.
const drawn = (params: string) => arrival(params, PROJECTS).replace(/(<input[^>]* value=")[^"]*/, '$1')

const PLAIN: Query = { q: '', sources: [], from: '', to: '', disciplines: [], page: 1, all: false, sort: 'relevance', verbatim: false }
// Each part of a search, as something other than the plain page's.
const OTHER: Query = {
  q: '"><img src=x> &amp; café',
  sources: ['surg'],
  from: '2010',
  to: '2020',
  disciplines: ['neuroscience'],
  page: 2,
  all: true,
  sort: 'recent',
  verbatim: true,
}

test('the frame is the page as the app first draws it, or is left to the app', () => {
  const parts = Object.keys(OTHER) as (keyof Query)[]
  const left = parts.filter((part) => {
    const params = searchUrl({ ...PLAIN, q: OTHER.q, [part]: OTHER[part] }, part === 'page' ? 2 : 1)
    const page = shown(params)
    if (page) expect(page).toEqual({ html: drawn(params), q: OTHER.q })
    return !page
  })
  expect(left).toEqual(['sources', 'from', 'to', 'disciplines'])
})

test('the frame shows the query as the app reads it', () => {
  for (const [params, q] of [['?q=+', ' '], ['?q=a&q=b', 'a'], ['?q=%E0%A4%A', '\ufffd%A'], ['?ref=x&q=sleep#top', 'sleep']])
    expect(shown(params)).toEqual({ html: drawn(params), q })
  expect(shown(searchUrl({ ...PLAIN, disciplines: MEMBERS.get(AREAS[0])! }, 1))).toBeNull()
  expect(shown(`?q=${'x'.repeat(MAX_QUERY)}`)).not.toBeNull()
  expect(shown(`?q=${'x'.repeat(MAX_QUERY + 1)}`)).toBeNull()
})

test('the frame holds the newest projects where the address asks for every project', () => {
  const newest = latest(PROJECTS, NEWEST)
  // As the app reads these addresses, they ask for no less.
  for (const params of ['', '?q=', '?ref=x', '?sort=recent&all=1&verbatim=1'])
    expect(shown(params)).toEqual({ html: arrival('', PROJECTS, newest), q: '', newest })
  expect(shown('?page=2')).toEqual({ html: drawn('?page=2'), q: '' })
})

test('the script ends only where it should', () => {
  expect(script.match(/<[/!a-z]/g)).toEqual(['<s', '</'])
})

afterEach(() => vi.unstubAllGlobals())

// The frame's controls as a visitor left them.
function controls(q: string, from: string, to: string, chips: boolean[]) {
  vi.stubGlobal('document', {
    querySelectorAll: (which: string) =>
      which === '.sources button' ? chips.map((on) => ({ matches: () => on })) : [q, from, to].map((value) => ({ value })),
  })
}

test('only what a visitor changed on the frame is taken from it', () => {
  const none = [false, false, false, false, false]
  // As the box shows them: without the line breaks, but with the spaces.
  for (const q of ['', 'sleep', ' sleep ', 'a\nb\r\nc']) {
    controls(q.replace(/[\r\n]/g, ''), '1980', '2026', none)
    expect(leftOnFrame(q)).toEqual({})
  }
  controls('sleepy', '2010', '2026', [true, false, true, false, false])
  expect(leftOnFrame('sleep')).toEqual({ q: 'sleepy', sources: ['surg', 'theses'], from: '2010' })
  controls('', '1980', '2020', none)
  expect(leftOnFrame('sleep')).toEqual({ q: '', to: '2020' })
})
