import { createElement, type ReactNode } from 'react'
import { type RootOptions } from 'react-dom/client'
import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { builtinEnvironments } from 'vitest/runtime'
import { type SearchResponse } from './api/types.ts'
import data from './result/fixtures.json'
import { fixture } from './result/fixtures.ts'
import { readUrl, searchUrl } from './search/query.ts'

// The search page from its HTML on: the script that shows its frame, what a
// visitor does there, and the app taking it over, or never coming.

const PROJECTS = 7821
// Drawn in Node, as the build does it, before there is a browser.
const { search } = await import('./draw.tsx')
const NEWEST = Object.keys(data).map(fixture)
const [, code] = search(PROJECTS, NEWEST).match(/^<script>(.*)<\/script>$/s)!
await builtinEnvironments['happy-dom'].setup(globalThis, {
  happyDOM: { settings: { handleDisabledFileLoadingAsSuccess: true } },
})
// Which happy-dom hasn't got.
Object.assign(document, { fonts: { ready: Promise.resolve() } })
const { TroubleNotice } = await import('./TroubleNotice.tsx')

// What React and the app report as errors, and the searches sent.
let errors: unknown[]
let sent: (string | null)[][]
// What each search is answered with.
const NONE: SearchResponse = { results: [], total: 0, weaker: 0, disciplines: [], empty: [], filed: null, read: [] }
let answer: () => Response | Promise<Response>
let unmount = () => {}
// Whether the app may draw the page anew.
let anew = false
vi.mock('react-dom/client', async (original) => {
  const real = await original<typeof import('react-dom/client')>()
  const hydrateRoot = (root: Element, app: ReactNode, options?: RootOptions) => {
    const made = real.hydrateRoot(root, app, { ...options, onRecoverableError: (e) => errors.push(e) })
    unmount = () => made.unmount()
    return made
  }
  const createRoot = (root: Element) => {
    if (!anew) expect.fail('the app drew the page anew')
    const made = real.createRoot(root)
    unmount = () => made.unmount()
    return made
  }
  return { ...real, hydrateRoot, createRoot }
})

const $ = <T extends HTMLElement>(which: string) => document.querySelector<T>(which)!
const box = () => $<HTMLInputElement>('.searchbox input')
const years = () => [...document.querySelectorAll<HTMLSelectElement>('.years select')]
const chosen = () => [...document.querySelectorAll('.sources .on')].map((chip) => chip.textContent)
const results = () => [...document.querySelectorAll('main .result')]
const region = () => $('main [role=status]')

beforeEach(() => {
  errors = []
  sent = []
  answer = () => Response.json(NONE)
  sessionStorage.clear()
  window.kept?.clear()
  vi.resetModules()
  vi.spyOn(console, 'error').mockImplementation((...said) => errors.push(said))
  vi.stubGlobal('fetch', async (url: string, { headers }: { headers: Record<string, string> }) => {
    if (!url.startsWith('/api/search')) return new Promise(() => {}) // the names, or an event
    sent.push([url.replace(/^.*\?|&?n=30&offset=0$/g, ''), headers['X-Cause'], headers['X-Seq']])
    return answer()
  })
})
afterEach(() => {
  unmount()
  unmount = () => {}
  anew = false
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

// The page as its HTML leaves it at an address, its first search sent.
async function open(params: string) {
  window.history.replaceState(null, '', `/${params}`)
  document.head.innerHTML = `<meta name="projects" content="${PROJECTS}"><script src="/assets/index-abc.js"></script>`
  document.body.innerHTML = '<div id="root"></div>'
  await import('./early.ts')
  new Function(code)()
  // happy-dom selects the option before the one it should.
  for (const year of years()) year.value = year.querySelector('[selected]')!.textContent
}
function type(text: string) {
  box().value = text
  box().dispatchEvent(new Event('input', { bubbles: true }))
}
function choose(end: number, year: number) {
  years()[end].value = String(year)
  years()[end].dispatchEvent(new Event('change', { bubbles: true }))
}
const press = (which: string) => $(which).click()
// The app comes, and searches n times in all.
async function comes(n: number) {
  await import('./main.tsx')
  await vi.waitFor(() => expect(sent).toHaveLength(n))
  await vi.waitFor(() => expect($('main .notice')).not.toBeNull())
  // Longer than a pause in typing, after which one more would be sent.
  await new Promise((r) => setTimeout(r, 250))
  expect(sent).toHaveLength(n)
  expect(errors).toEqual([])
}

// What the frame's controls hold.
const held = () => [box().value, chosen(), ...years().map((y) => y.value)]

test('the app takes over what was typed and chosen on the frame, and searches it after the address’s own search', async () => {
  await open('?q=sleep')
  type('sleepy')
  press('.sources button')
  press('.sources button:nth-child(3)')
  choose(0, 2010)
  await comes(2)
  expect(held()).toEqual(['sleepy', ['Grants', 'Theses'], '2010', '2026'])
  expect(sent).toEqual([
    ['q=sleep', 'load', '1'],
    ['q=sleepy&source=surg&source=theses&from=2010', 'type', '2'],
  ])
})

test('a query cleared on the frame stays so, and what was chosen with it is searched', async () => {
  await open('?q=sleep')
  press('.feedback-open')
  type('sleepy')
  press('.sources button')
  choose(1, 2020)
  press('.clear')
  expect(held()).toEqual(['', ['Grants'], '1980', '2020'])
  await comes(2)
  expect(held()).toEqual(['', ['Grants'], '1980', '2020'])
  expect(sent[1]).toEqual(['source=surg&to=2020', 'type', '2'])
  // Only what was pressed last is pressed again.
  expect($('.sheet')).toBeNull()
  // The app's own chips, which put back what the frame's put on.
  press('.sources button')
  await vi.waitFor(() => expect(sent[2]).toEqual(['to=2020', 'filter', '3']))
})

test('a filter alone is searched as one, and a button that needs the app is pressed again', async () => {
  await open('')
  press('.sources button:nth-child(2)')
  press('.feedback-open')
  await comes(2)
  expect(sent).toEqual([
    ['', 'load', '1'],
    ['source=expo', 'filter', '2'],
  ])
  expect($('.sheet')).not.toBeNull()
  expect(results()).toEqual([])
})

test('a frame left alone is searched once', async () => {
  await open('?q=+sleep+')
  await comes(1)
  expect(held()).toEqual([' sleep ', [], '1980', '2026'])
})

test('a visitor who went back while the app was on its way is shown that address, searched once', async () => {
  await open('?q=sleep')
  window.history.replaceState(null, '', '/?q=coral&source=expo&page=2')
  anew = true
  await comes(2)
  expect(sent).toEqual([
    ['q=sleep', 'load', '1'],
    ['q=coral&source=expo&n=30&offset=30', 'load', '2'],
  ])
})

// The answer to a search for every project, and one that is held until it is let go.
const all = () => Response.json({ ...NONE, total: PROJECTS, results: NEWEST.map((p) => ({ ...p, named: [] })) })
function wait(make: () => Response) {
  let go = () => {}
  answer = () => new Promise((r) => (go = () => r(make())))
  return () => go()
}
const taken = () => vi.waitFor(() => expect(window.framed).toBeNull())

test('the newest projects are there before the app, which adds the rest without moving them', async () => {
  const go = wait(all)
  const scroll = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  const beacon = vi.fn<(url: string, body: string) => boolean>(() => true)
  Object.assign(navigator, { sendBeacon: beacon })
  await open('')
  const before = results()
  const [count, shown] = [$('.tally').textContent, before.map((r) => r.querySelector('h2')!.textContent)]
  expect(count).toBe('7,821 projects')
  await import('./main.tsx')
  await taken()
  expect([results(), $('.pager'), $('footer')]).toEqual([before, null, null])
  // Logged as a click on a result of the search the page sent, here one that
  // opens the project in a tab of its own.
  before[2].querySelector('h2 a')!.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, ctrlKey: true }))
  expect(JSON.parse(beacon.mock.calls[0][1])).toMatchObject({ kind: 'click', project: NEWEST[2].id, on: 'search', seq: 1, rank: 3, link: 'page' })
  go()
  await vi.waitFor(() => expect(results()).toHaveLength(NEWEST.length))
  expect(results().slice(0, before.length)).toEqual(before)
  expect(before.map((r) => r.querySelector('h2')!.textContent)).toEqual(shown)
  expect([$('.tally').textContent, !!$('.pager'), !!$('footer')]).toEqual([count, true, true])
  expect(scroll).not.toHaveBeenCalled()
  expect([sent, errors]).toEqual([[['', 'load', '1']], []])
})

test('the newest projects stay when no answer can be had, which the page says', async () => {
  answer = () => new Response('error', { status: 500 })
  await open('')
  const before = results()
  await import('./main.tsx')
  await vi.waitFor(() => expect(region().outerHTML).toBe(said('broken')))
  expect([results(), document.querySelectorAll('.tally').length]).toEqual([before, 1])
})

test('the newest projects are not shown for another address the visitor went to', async () => {
  wait(all)
  await open('')
  expect(results()).not.toEqual([])
  window.history.replaceState(null, '', '/?q=coral')
  anew = true
  await import('./main.tsx')
  await vi.waitFor(() => expect(box().value).toBe('coral'))
  expect(results()).toEqual([])
})

// The app's script can't be had.
const fail = () => $('script').dispatchEvent(new Event('error'))
// Presses a key in the box, and gives whether the box then takes it.
const key = (key: string, init = {}) => box().dispatchEvent(new KeyboardEvent('keydown', { key, cancelable: true, ...init }))
const enter = () => key('Enter')
// The addresses the page goes to while this is done.
function gone(done: () => void) {
  const go = vi.spyOn(window.location, 'href', 'set').mockImplementation(() => {})
  done()
  const to = go.mock.calls.map(([url]) => url)
  go.mockRestore()
  return to
}
const said = (trouble: 'stopped' | 'broken') => renderToStaticMarkup(createElement(TroubleNotice, { trouble, onAgain: () => {} }))

test('the page says so when the app can’t be had, or fails as it starts', async () => {
  await open('?q=sleep')
  expect(gone(enter)).toEqual([])
  fail()
  expect(region().outerHTML).toBe(said('stopped'))
  const [clicked, entered] = [gone(() => press('main button')), gone(enter)]
  expect([clicked, entered]).toEqual([['?q=sleep'], ['?q=sleep']])
  expect(gone(() => key('Enter', { isComposing: true }))).toEqual([])
  expect(key('y')).toBe(true)

  await open('?q=sleep')
  window.onerror!('', 'chrome-extension://another/index.js')
  expect(region().textContent).toBe('')
  window.onerror!('', $<HTMLScriptElement>('script').src)
  expect(region().outerHTML).toBe(said('broken'))
  expect(gone(enter)).toEqual(['?q=sleep'])

  await open('')
  const drawn = results()
  fail()
  expect([$('main').children[0].outerHTML, [...$('main').children].slice(1)]).toEqual([said('stopped'), drawn])
})

test('a page left to the app says so too, and tries its own address again', async () => {
  await open('?q=sleep&source=expo&page=2')
  fail()
  expect(said('stopped')).toContain($('#root').innerHTML)
  expect(gone(() => press('#root button'))).toEqual(['?q=sleep&source=expo&page=2'])
})

test.each([
  ['as it was', () => {}],
  ['with another query', () => type('naps & rest')],
  ['with a source', () => press('.sources button:nth-child(2)')],
  [
    'with filters and no query',
    () => {
      press('.clear')
      press('.sources button:nth-child(2)')
      press('.sources button:nth-child(5)')
      choose(0, 2010)
      choose(1, 2020)
    },
  ],
])('trying again %s goes where the app would have gone', async (_, edit) => {
  const address = '?q=sleep&all=1&verbatim=1&sort=recent&page=3'
  await open(address)
  fail()
  edit()
  const [to] = gone(enter)
  // As the app on the new page puts it.
  window.history.replaceState(null, '', to)
  const query = readUrl()
  const put = searchUrl(query, query.page)
  await open(address)
  edit()
  await import('./main.tsx')
  await vi.waitFor(() => expect([window.framed, window.location.search]).toEqual([null, put]))
})

test('once the app has come, the frame’s script does nothing more', async () => {
  await open('')
  await comes(1)
  expect([window.onclick, window.onerror]).toEqual([null, null])
})
