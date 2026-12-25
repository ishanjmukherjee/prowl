// @vitest-environment happy-dom
import { createElement } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { type SearchResponse } from './api/types.ts'
import { App } from './App.tsx'
import data from './result/fixtures.json'
import { fixture } from './result/fixtures.ts'
import { onScreen } from './telemetry.ts'

// Moves between searches, in the whole app. Most go Back: Forward goes the same
// way, but happy-dom forgets the entries ahead at every replaceState, as each
// search makes.

const projects = Object.keys(data).map(fixture)
const HEIGHT = 1000 // of each result, under a header as tall

type Sent = { url: string; headers: Record<string, string>; answer: (body: SearchResponse | number) => void }
let sent: Sent[]
let root: Root

// Every page of every search has other results.
function answer(url: string): SearchResponse {
  const at = [...url].reduce((sum, c) => sum + c.charCodeAt(0), 0)
  const results = [0, 1, 2].map((i) => ({ ...projects[(at + i) % projects.length], named: [] }))
  return { results, total: 90, weaker: 0, disciplines: [], empty: [], filed: null, read: [] }
}
const titles = () => [...document.querySelectorAll('main .result h2')].map((h) => h.textContent)
const asked = () => sent.map(({ url, headers: h }) => [new URL(url, 'https://prowl.nu').search, h['X-Cause'], h['X-Seq'], h['X-Shown']])
const last = () => sent[sent.length - 1]
const next = () => document.querySelector<HTMLElement>('.pager a[rel=next]')!.click()

// Waits for the next search to be sent, and answers it unless told not to.
async function searched(n: number, answered = true) {
  await vi.waitFor(() => expect(sent).toHaveLength(n))
  if (!answered) return
  const { url } = last()
  last().answer(answer(url))
  await vi.waitFor(() => expect(onScreen.seq).toBe(n))
  await turn()
}
// Lets what was just answered or done be drawn.
const turn = () => new Promise((r) => setTimeout(r))
async function go(delta: number) {
  window.history.go(delta)
  await turn()
}

beforeEach(async () => {
  sent = []
  onScreen.seq = null
  sessionStorage.clear()
  window.kept?.clear()
  // As if asked before, so that the feedback question stays out of the way.
  localStorage.setItem('asked', JSON.stringify({ at: Date.now(), answered: true }))
  vi.stubGlobal('navigator', Object.assign(Object.create(navigator), { sendBeacon: () => true }))
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('fetch', (url: string, { headers, signal }: { headers: Record<string, string>; signal: AbortSignal }) => {
    if (url === `/api/project/${projects[0].share}`) return Promise.resolve(new Response(JSON.stringify({ project: projects[0], similar: [] })))
    if (!url.startsWith('/api/search')) return new Promise(() => {}) // the names, or an event
    return new Promise((resolve, reject) => {
      signal.addEventListener('abort', () => reject(signal.reason))
      const answer = (body: SearchResponse | number) =>
        resolve(typeof body === 'number' ? new Response('error', { status: body }) : new Response(JSON.stringify(body)))
      sent.push({ url, headers, answer })
    })
  })
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function (this: Element) {
    const main = document.querySelector('main')!
    const top = HEIGHT * (1 + [...main.children].filter((el) => el.matches('.result, .ask')).indexOf(this)) - window.scrollY
    return new DOMRect(0, top, 100, HEIGHT)
  })
  // Which happy-dom hasn't got.
  Object.assign(document, { fonts: { ready: Promise.resolve() } })
  document.body.innerHTML = '<div id="root"></div>'
  root = createRoot(document.getElementById('root')!)
})
async function open(path: string) {
  window.history.pushState(null, '', path)
  root.render(createElement(App))
  await turn()
}
afterEach(() => {
  root.unmount()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

test('Back shows the page before at once, where the visitor was, and the log is told as ever', async () => {
  await open('/?q=sleep')
  await searched(1)
  const one = titles()
  window.scrollTo(0, 2300)
  next()
  await searched(2)
  const two = titles()
  expect(two).not.toEqual(one)
  expect(window.scrollY).toBe(0)
  window.scrollTo(0, 1200)
  next()
  await searched(3)
  expect(titles()).not.toEqual(two)

  await go(-1)
  expect([titles(), window.scrollY]).toEqual([two, 1200])
  await searched(4, false)
  // The answer changes nothing on the page.
  const changes: MutationRecord[] = []
  const observer = new MutationObserver((l) => changes.push(...l))
  observer.observe(document.querySelector('main')!, { subtree: true, childList: true, characterData: true, attributes: true })
  await searched(4)
  observer.disconnect()
  expect(changes).toEqual([])
  expect(window.scrollY).toBe(1200)

  await go(-1)
  expect([titles(), window.scrollY]).toEqual([one, 2300])
  await searched(5)
  expect(asked()).toEqual([
    ['?q=sleep&n=30&offset=0', 'load', '1', undefined],
    ['?q=sleep&n=30&offset=30', 'page', '2', '1'],
    ['?q=sleep&n=30&offset=60', 'page', '3', '2'],
    ['?q=sleep&n=30&offset=30', 'back', '4', '3'],
    ['?q=sleep&n=30&offset=0', 'back', '5', '4'],
  ])
})

test('nothing is said of an answer that doesn’t come, until the visitor asks for something else', async () => {
  await open('/?q=sleep')
  await searched(1)
  const one = titles()
  next()
  await searched(2)
  await go(-1)
  await searched(3, false)
  last().answer(500)
  await new Promise((r) => setTimeout(r, 20))
  expect(titles()).toEqual(one)
  expect(document.querySelector('main [role=status]')!.textContent).toBe('')
  // What is on screen is still the first search's.
  expect(onScreen.seq).toBe(1)

  next()
  await searched(4, false)
  last().answer(500)
  await vi.waitFor(() => expect(document.querySelector('main [role=status]')!.textContent).toContain('went wrong'))
})

test('Back before an answer came asks again, and doesn’t show the search before as if it were its answer', async () => {
  await open('/?q=sleep')
  await searched(1)
  const chip = [...document.querySelectorAll<HTMLElement>('.sources .chip')][0]
  chip.click()
  await searched(2, false)
  next()
  await searched(3)
  const two = titles()
  await go(-1)
  expect(titles()).toEqual(two)
  await searched(4)
  expect(asked()[3]).toEqual(['?q=sleep&source=surg&n=30&offset=0', 'back', '4', '3'])
  expect(titles()).toEqual(answer(last().url).results.map((p) => p.title))
})

test('an abstract left open is open on Back', async () => {
  await open('/?q=sleep')
  await searched(1)
  // Line boxes, so that every abstract runs past its clamp.
  vi.spyOn(Element.prototype, 'getClientRects').mockReturnValue([1, 2, 3, 4, 5, 6].map((y) => new DOMRect(0, y)) as never)
  next()
  await searched(2)
  const more = document.querySelector<HTMLElement>('.more')!
  const text = more.parentElement!.textContent
  more.click()
  await vi.waitFor(() => expect(document.querySelector('.clamp')!.textContent).not.toBe(text))
  next()
  await searched(3)
  await go(-1)
  expect(document.querySelector('.text')!.className).toBe('text')
})

test('Forward to a search made on a project’s page shows it at once', async () => {
  await open(`/p/${projects[0].share}`)
  await vi.waitFor(() => expect(titles()).toHaveLength(1))
  document.querySelector<HTMLElement>('.result .people button, .result .people a')!.click()
  await searched(1)
  const found = titles()
  window.scrollTo(0, 2300)
  await go(-1)
  await vi.waitFor(() => expect(titles()).toEqual([projects[0].title]))
  await go(1)
  expect([titles(), window.scrollY]).toEqual([found, 2300])
  await searched(2)
  expect(asked().map(([, ...told]) => told)).toEqual([
    ['name', '1', undefined],
    ['load', '2', '1'],
  ])
})

test('a filter is searched at once, and of several changed in a row only the first and the last', async () => {
  await open('/?q=sleep')
  await searched(1)
  const chips = [...document.querySelectorAll<HTMLElement>('.sources .chip')]
  chips[0].click()
  await turn()
  await turn()
  expect(sent).toHaveLength(2)
  for (const chip of chips.slice(1, 4)) {
    chip.click()
    await turn()
  }
  await searched(3)
  await new Promise((r) => setTimeout(r, 250))
  expect(asked().map(([url, cause]) => [url!.replace('&n=30&offset=0', ''), cause])).toEqual([
    ['?q=sleep', 'load'],
    ['?q=sleep&source=surg', 'filter'],
    [expect.stringMatching(/^\?q=sleep(&source=\w+){4}$/), 'filter'],
  ])
})
