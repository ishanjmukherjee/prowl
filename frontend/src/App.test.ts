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

type Init = { headers: Record<string, string>; signal: AbortSignal; priority?: string }
type Sent = Init & { url: string; answer: (body: SearchResponse | number) => void }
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
const notice = () => document.querySelector('main [role=status]')!.textContent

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
// As a visitor does. happy-dom tells no one of a scroll.
function scroll(y: number) {
  window.scrollTo(0, y)
  window.dispatchEvent(new Event('scroll'))
}
// What changes in the results while act runs.
async function changes(act: () => Promise<unknown>) {
  const seen: MutationRecord[] = []
  const observer = new MutationObserver((l) => seen.push(...l))
  observer.observe(document.querySelector('main')!, { subtree: true, childList: true, characterData: true, attributes: true })
  await act()
  observer.disconnect()
  return seen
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
  vi.stubGlobal('fetch', (url: string, { headers, signal, priority }: Init) => {
    if (url === `/api/project/${projects[0].share}`) return Promise.resolve(new Response(JSON.stringify({ project: projects[0], similar: [] })))
    if (!url.startsWith('/api/search')) return new Promise(() => {}) // the names, or an event
    return new Promise((resolve, reject) => {
      signal.addEventListener('abort', () => reject(signal.reason))
      const answer = (body: SearchResponse | number) =>
        resolve(typeof body === 'number' ? new Response('error', { status: body }) : new Response(JSON.stringify(body)))
      sent.push({ url, headers, signal, priority, answer })
    })
  })
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function (this: Element) {
    const main = document.querySelector('main')!
    const top = HEIGHT * (1 + [...main.children].filter((el) => el.matches('.result, .ask, .pager')).indexOf(this)) - window.scrollY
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
  expect(await changes(() => searched(4))).toEqual([])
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
  expect(notice()).toBe('')
  // What is on screen is still the first search's.
  expect(onScreen.seq).toBe(1)

  next()
  await searched(4, false)
  last().answer(500)
  await vi.waitFor(() => expect(notice()).toContain('went wrong'))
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

const NEAR = 4 * HEIGHT - 2 * window.innerHeight + 1 // the pager comes after three results

// Each has a search of its own: what one leaves is kept, and shown if asked for again.
test('the next page, asked for near the end of this one, is shown on the press, and the log is told as ever', async () => {
  await open('/?q=reef')
  await searched(1)
  const one = titles()
  scroll(NEAR - 1)
  scroll(NEAR - 2)
  expect(sent).toHaveLength(1)
  scroll(NEAR)
  scroll(NEAR + 500)
  expect(sent).toHaveLength(2)
  expect(last().priority).toBe('low')
  const body = answer(last().url)
  last().answer(body)
  await turn()
  expect(titles()).toEqual(one)

  next()
  await searched(3, false)
  await turn()
  expect([titles(), window.scrollY, onScreen.seq]).toEqual([body.results.map((p) => p.title), 0, 2])
  expect(document.querySelector('.searchbox.loading')).toBe(null)
  expect(
    await changes(async () => {
      last().answer(body)
      await turn()
      await turn()
    }),
  ).toEqual([])

  // Back puts the page where the visitor was, which is no sign of going on.
  await go(-1)
  scroll(window.scrollY)
  await searched(4, false)
  expect([titles(), window.scrollY]).toEqual([one, NEAR + 500])
  expect(asked().slice(1)).toEqual([
    ['?q=reef&n=30&offset=30', 'ahead', undefined, undefined],
    ['?q=reef&n=30&offset=30', 'page', '2', '1'],
    ['?q=reef&n=30&offset=0', 'back', '3', '2'],
  ])
})

test('after a press, whichever answer comes first is shown, and nothing is said of the other', async () => {
  await open('/?q=memory')
  await searched(1)
  scroll(NEAR)
  next()
  await searched(3, false)
  const [, ahead, pressed] = sent
  const body = answer(ahead.url)
  ahead.answer(body)
  await turn()
  await turn()
  expect([titles(), onScreen.seq]).toEqual([body.results.map((p) => p.title), 2])
  pressed.answer(500)
  await new Promise((r) => setTimeout(r, 20))
  expect(notice()).toBe('')

  scroll(0)
  scroll(NEAR)
  next()
  await searched(5, false)
  const real = answer(last().url)
  last().answer(real)
  await vi.waitFor(() => expect(titles()).toEqual(real.results.map((p) => p.title)))
  expect(sent[3].signal.aborted).toBe(true)
})

test('a next page that doesn’t come ahead is asked for once, and waited for on the press', async () => {
  await open('/?q=coral')
  await searched(1)
  const one = titles()
  scroll(NEAR)
  last().answer(500)
  await turn()
  scroll(NEAR + 1)
  expect(sent).toHaveLength(2)
  expect(notice()).toBe('')
  next()
  await searched(3, false)
  await turn()
  expect(titles()).toEqual(one)
  last().answer(500)
  await vi.waitFor(() => expect(notice()).toContain('went wrong'))
})

test('a next page asked for ahead is given up when the search changes, and never shown for another', async () => {
  await open('/?q=jazz')
  await searched(1)
  scroll(NEAR)
  const [, ahead] = sent
  document.querySelector<HTMLElement>('.sources .chip')!.click()
  await turn()
  expect(ahead.signal.aborted).toBe(true)
  // Nor is one asked for while that search is on its way.
  scroll(NEAR + 1)
  await searched(3, false)
  const body = answer(last().url)
  last().answer(body)
  await vi.waitFor(() => expect(titles()).toEqual(body.results.map((p) => p.title)))
  expect(asked().map(([, cause]) => cause)).toEqual(['load', 'ahead', 'filter'])
})

test('no next page is asked for ahead at the last one, or where the browser saves data', async () => {
  await open('/?q=opera&page=3')
  await searched(1)
  scroll(NEAR)
  Object.assign(navigator, { connection: { saveData: true } })
  document.querySelector<HTMLElement>('.pager a[rel=prev]')!.click()
  await searched(2)
  scroll(0)
  scroll(NEAR)
  expect(sent).toHaveLength(2)
})

// What a pointer does on a control, as a browser tells of it: moved by a
// distance, but for one lying still that the control came under.
function pointer(type: 'move' | 'out' | 'down', el: Element, more: PointerEventInit = {}) {
  el.dispatchEvent(new PointerEvent(`pointer${type}`, { bubbles: true, pointerType: 'mouse', button: type === 'down' ? 0 : -1, movementX: 1, ...more }))
}
const chip = (n: number) => document.querySelectorAll<HTMLElement>('.sources .chip')[n]
const pause = (ms: number) => new Promise((r) => setTimeout(r, ms))
const RESTED = 120 // ms, longer than ahead.ts waits

test('a filter a mouse rests on is asked for ahead and shown on the press, and the log is told as ever', async () => {
  await open('/?q=reef&page=2')
  await searched(1)
  const before = titles()
  // Passing over one, or lying still as one comes under it, asks for nothing.
  pointer('move', chip(0))
  pointer('out', chip(0))
  pointer('move', chip(1), { movementX: 0 })
  await pause(RESTED)
  expect(sent).toHaveLength(1)

  pointer('move', chip(1))
  await pause(RESTED)
  pointer('move', chip(1))
  expect(sent).toHaveLength(2)
  expect(last().priority).toBe('low')
  const body = answer(last().url)
  last().answer(body)
  await turn()
  expect(titles()).toEqual(before)
  pointer('down', chip(1))
  expect(sent).toHaveLength(2)

  chip(1).click()
  await searched(3, false)
  await turn()
  expect([titles(), onScreen.seq]).toEqual([body.results.map((p) => p.title), 2])
  expect(
    await changes(async () => {
      last().answer(body)
      await turn()
      await turn()
    }),
  ).toEqual([])
  // Still on it, the mouse says nothing of its being pressed again.
  pointer('move', chip(1))
  await pause(RESTED)
  expect(asked().slice(1)).toEqual([
    ['?q=reef&source=expo&n=30&offset=0', 'ahead', undefined, undefined],
    ['?q=reef&source=expo&n=30&offset=0', 'filter', '2', '1'],
  ])
})

test('a search asked for ahead ends one still on its way, not one that has come, and a press elsewhere ends it', async () => {
  await open('/?q=memory')
  await searched(1)
  scroll(NEAR)
  const page2 = answer(last().url)
  last().answer(page2)
  await turn()
  pointer('down', chip(0), { pointerType: 'touch' })
  pointer('down', chip(1), { pointerType: 'touch' })
  expect(sent.map((s) => s.signal.aborted)).toEqual([false, false, true, false])
  scroll(NEAR + 1)
  expect(sent).toHaveLength(4)

  next()
  await searched(5, false)
  await turn()
  expect(titles()).toEqual(page2.results.map((p) => p.title))
  expect(sent[3].signal.aborted).toBe(true)
  expect(asked().map(([, cause]) => cause)).toEqual(['load', 'ahead', 'ahead', 'ahead', 'page'])
})

test.each([
  ['a.name', 'name'],
  ['a.tag', 'filter'],
  ['.filed a', 'filter'],
  ['.pager a[rel=next]', 'page'],
])('%s is asked for ahead as a mouse presses it, for the search its click then makes', async (css, cause) => {
  await open('/?q=jazz&source=expo&source=theses&discipline=history&discipline=physics&all=1')
  await searched(1)
  const link = document.querySelector<HTMLElement>(`main ${css}`)!
  pointer('move', link)
  await pause(RESTED)
  pointer('down', link, { pointerType: 'touch' })
  pointer('down', link, { ctrlKey: true })
  pointer('down', link, { button: 2 })
  expect(sent).toHaveLength(1)
  pointer('down', link)
  link.click()
  await searched(3, false)
  const [, ahead, pressed] = sent
  expect([ahead.url, ahead.headers['X-Cause'], pressed.headers['X-Cause']]).toEqual([pressed.url, 'ahead', cause])
})
