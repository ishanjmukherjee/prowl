// @vitest-environment happy-dom
import { createElement } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { type SearchResponse } from './api/types.ts'
import { App } from './App.tsx'
import data from './result/fixtures.json'
import { fixture } from './result/fixtures.ts'
import { onScreen } from './telemetry.ts'

// Moves between searches and projects, in the whole app. Most go Back: Forward goes the same
// way, but happy-dom forgets the entries ahead at every replaceState, as each
// search makes.

const projects = Object.keys(data).map(fixture)
const HEIGHT = 1000 // of each result, under a header as tall

type Init = { headers: Record<string, string>; signal: AbortSignal; priority?: string }
type Sent = Init & { url: string; answer: (body: SearchResponse | number) => void }
let sent: Sent[]
// The projects asked for, answered at once unless they are held.
let pages: { number: string; answer: (status?: number) => void }[]
let held: boolean
// The app's script as the server names it, and what it was sent of feedback.
let app: string
let answers: object[]
let root: Root

// Every page of every search has other results.
function answer(url: string): SearchResponse {
  const at = [...url].reduce((sum, c) => sum + c.charCodeAt(0), 0)
  const results = [0, 1, 2].map((i) => ({ ...projects[(at + i) % projects.length], named: [] }))
  return { results, total: 90, weaker: 0, disciplines: [], counts: { sources: {}, disciplines: {} }, filed: null, read: [] }
}
const likeIt = (number: string) => projects.filter((p) => String(p.share) !== number).slice(0, 2)
const titles = () => [...document.querySelectorAll('main .result h2')].map((h) => h.textContent)
const asked = () => sent.map(({ url, headers: h }) => [new URL(url, 'https://prowl.nu').search, h['X-Cause'], h['X-Seq'], h['X-Shown']])
const last = () => sent[sent.length - 1]
const next = () => document.querySelector<HTMLElement>('.pager a[rel=next]')!.click()
const type = (name: string) => document.querySelector<HTMLElement>(`.types [aria-label='${name}']`)!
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
// The menus over the results in a narrow window, and what the open one holds.
const menu = (name: 'years' | 'field') => document.querySelector<HTMLElement>(`[aria-controls=menu-${name}]`)!
const dropdown = () => document.querySelector<HTMLElement>('.dropdown')
// Lets what was just answered or done be drawn.
const turn = () => new Promise((r) => setTimeout(r))
async function go(delta: number) {
  window.history.go(delta)
  await turn()
}
const width = (w: number) =>
  (window as unknown as { happyDOM: { setViewport: (v: object) => void } }).happyDOM.setViewport({ width: w, height: 768 })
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
  pages = []
  held = false
  app = '/api/request.ts'
  answers = []
  onScreen.seq = null
  sessionStorage.clear()
  window.kept?.clear()
  // As if asked before, so that the feedback question stays out of the way.
  localStorage.setItem('asked', JSON.stringify({ at: Date.now(), answered: true }))
  vi.stubGlobal('navigator', Object.assign(Object.create(navigator), { sendBeacon: () => true }))
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('fetch', (url: string, { headers, signal, priority, body }: Init & { body?: string }) => {
    if (url === '/api/feedback') {
      answers.push(JSON.parse(body!))
      return Promise.resolve(new Response('{}'))
    }
    const number = url.match(/^\/api\/project\/(\d+)$/)?.[1]
    if (number)
      return new Promise((resolve) => {
        const page = { project: projects.find((p) => String(p.share) === number), similar: likeIt(number) }
        pages.push({ number, answer: (status = 200) => resolve(new Response(JSON.stringify(page), { status, headers: { 'X-App': app } })) })
        if (!held) pages[pages.length - 1].answer()
      })
    if (url === '/api/names') return Promise.resolve(new Response(JSON.stringify({ names: [['Ken Paller', 3, true]] })))
    if (!url.startsWith('/api/site/search')) return new Promise(() => {}) // an event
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
  // The filters are over the results, as in a narrow window.
  width(800)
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
  vi.unstubAllEnvs()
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
  type('Summer grants').click()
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
  await vi.waitFor(() => expect(titles()).toHaveLength(3))
  document.querySelector<HTMLElement>('.result .people button, .result .people a')!.click()
  await searched(1)
  const found = titles()
  window.scrollTo(0, 2300)
  await go(-1)
  await vi.waitFor(() => expect(titles()[0]).toBe(projects[0].title))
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
  type('Summer grants').click()
  await turn()
  await turn()
  expect(sent).toHaveLength(2)
  for (const name of ['School-year grants', 'Expo projects', 'Honors theses']) {
    type(name).click()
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

const links = () => [...document.querySelectorAll<HTMLElement>('main .result h2 a')]
// Opens a result's project, with those like it unless they are held.
async function openProject(i: number) {
  links()[i].click()
  await turn()
  if (!held) await vi.waitFor(() => expect(titles()).toHaveLength(3))
}
const under = () => document.querySelector('main')!.lastElementChild!.textContent

test('a result’s title opens its project at once, and those like it follow', async () => {
  await open('/?q=dreams')
  await searched(1)
  window.scrollTo(0, 2300)
  held = true
  const [, link] = links()
  const title = link.textContent
  link.click()
  await turn()
  expect(window.location.pathname).toBe(link.getAttribute('href'))
  expect([titles(), window.scrollY, document.title]).toEqual([[title], 0, `${title} — Prowl`])
  expect(under()).toBe('Loading…')
  // Where a screen reader reads on from.
  const heading = document.querySelector('main h2')
  expect(document.activeElement).toBe(heading)
  expect(pages).toHaveLength(1)
  pages[0].answer()
  await vi.waitFor(() => expect(titles()).toHaveLength(3))
  expect(document.querySelector('main h2')).toBe(heading)
  expect(titles()).toEqual([title, ...likeIt(pages[0].number).map((p) => p.title)])
})

test('Back from a project shows the results as they were left, and asks for nothing', async () => {
  await open('/?q=naps')
  await searched(1)
  const found = titles()
  window.scrollTo(0, 2300)
  links()[1].focus()
  await openProject(1)
  await openProject(1)
  const [first, second] = pages.map((p) => `/p/${p.number}`)
  expect([window.location.pathname, first === second]).toEqual([second, false])
  await go(-1)
  expect([window.location.pathname, titles().length]).toEqual([first, 3])
  await go(-1)
  expect([titles(), window.scrollY, document.title]).toEqual([found, 2300, 'Prowl'])
  expect(document.activeElement).toBe(links()[1])
  await new Promise((r) => setTimeout(r, 20))
  expect([sent.length, pages.length]).toEqual([1, 2])
  // What is on screen is the first search's, to the log too.
  next()
  await searched(2)
  expect(asked()[1]).toEqual(['?q=naps&n=30&offset=30', 'page', '2', '1'])
})

test('a search made on a project opened from results is told as one made where no results were', async () => {
  await open('/?q=rest')
  await searched(1)
  await openProject(0)
  document.querySelector<HTMLElement>('.result .people button, .result .people a')!.click()
  await searched(2)
  expect(asked()[1].slice(1)).toEqual(['name', '2', undefined])
  await go(-1)
  // As when Back leads from a search to the project it was made on.
  expect([titles().length, pages.length]).toEqual([3, 2])
})

test('when those like a project don’t come, it says so under it', async () => {
  await open('/?q=insomnia')
  await searched(1)
  held = true
  await openProject(0)
  pages[0].answer(500)
  await vi.waitFor(() => expect(under()).toContain('went wrong'))
  expect(titles()).toHaveLength(1)
})

test('a click that opens a title elsewhere is left to the browser', async () => {
  await open('/?q=yawning')
  await searched(1)
  const taken: boolean[] = []
  const see = (e: Event) => {
    taken.push(e.defaultPrevented)
    e.preventDefault()
  }
  document.addEventListener('click', see)
  const click = (how: MouseEventInit) => links()[0].dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, ...how }))
  for (const key of ['metaKey', 'ctrlKey', 'shiftKey', 'altKey']) click({ [key]: true })
  expect(window.location.pathname).toBe('/')
  click({})
  document.removeEventListener('click', see)
  expect(taken).toEqual([false, false, false, false, true])
})

test('the second click of a double click on a title does nothing to the page it opened', async () => {
  await open('/?q=dozing')
  await searched(1)
  await openProject(0)
  await vi.waitFor(() => expect(titles()).toHaveLength(3))
  const path = window.location.pathname
  const click = (el: Element, detail: number) => el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, detail }))
  const name = () => document.querySelector('.result .people button, .result .people a')!
  click(name(), 2)
  await turn()
  expect(window.location.pathname).toBe(path)
  // One that starts on the page is the page's, its second click too.
  click(document.querySelector('main')!, 1)
  click(name(), 2)
  await turn()
  expect(window.location.pathname).toBe('/')
})

test('what was written as feedback is sent with the search it was written on, though a project was opened since', async () => {
  localStorage.clear()
  vi.stubGlobal(
    'IntersectionObserver',
    class {
      observe() {}
      disconnect() {}
    },
  )
  await open('/?q=siesta')
  await searched(1)
  // The question is put when the visitor is back from a link they followed.
  document.querySelector('main .result a[target="_blank"]')!.dispatchEvent(new MouseEvent('auxclick', { bubbles: true, button: 1 }))
  document.dispatchEvent(new Event('visibilitychange'))
  await turn()
  document.querySelector<HTMLElement>('.ask fieldset input')!.click()
  await turn()
  const box = document.querySelector<HTMLTextAreaElement>('.ask textarea')!
  Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value')!.set!.call(box, 'dreams')
  box.dispatchEvent(new Event('input', { bubbles: true }))
  await openProject(0)
  expect(window.location.pathname).toMatch(/^\/p\//)
  await vi.waitFor(() => expect(answers).toHaveLength(2))
  expect(answers[1]).toMatchObject({ text: 'dreams', path: '/', search: '?q=siesta', seq: 1 })
})

test('a project’s page is shown for its own address alone', async () => {
  await open(`/p/${projects[0].share}`)
  await vi.waitFor(() => expect(titles()).toHaveLength(3))
  await openProject(1)
  const { pathname } = window.location
  // Another script, as a browser's extension runs, writes over what the app keeps in the entry.
  window.history.replaceState(null, '')
  held = true
  await openProject(1)
  await go(-1)
  expect(window.location.pathname).toBe(pathname)
  // It is asked for, and until it comes the tab isn't called by the project before.
  expect([titles(), document.title]).toEqual([[], 'Prowl'])
  await vi.waitFor(() => expect(`/p/${pages[pages.length - 1].number}`).toBe(pathname))
  pages[pages.length - 1].answer()
  await vi.waitFor(() => expect(links()[0]?.getAttribute('href')).toBe(pathname))
})

test('the row of types is as far along on Back as it was', async () => {
  await open('/?q=drowsy')
  await searched(1)
  document.querySelector('.types')!.scrollLeft = 120
  await openProject(0)
  await go(-1)
  expect(document.querySelector('.types')!.scrollLeft).toBe(120)
})

test('in Safari a title loads its project’s page', async () => {
  vi.stubGlobal('GestureEvent', class {})
  await open('/?q=insomnia')
  await searched(1)
  let taken: boolean | undefined
  const see = (e: Event) => {
    taken = e.defaultPrevented
    e.preventDefault()
  }
  document.addEventListener('click', see, { once: true })
  links()[0].click()
  expect([taken, window.location.pathname]).toEqual([false, '/'])
})

test('once the server has another app, the next project opened loads its page', async () => {
  await open('/?q=snoring')
  await searched(1)
  vi.stubEnv('PROD', true)
  await openProject(0)
  await go(-1)
  await openProject(0)
  expect(window.location.pathname).toMatch(/^\/p\//)
  app = '/assets/index-new.js'
  await go(-1)
  await openProject(2)
  await go(-1)
  let taken: boolean | undefined
  const see = (e: Event) => {
    taken = e.defaultPrevented
    e.preventDefault()
  }
  document.addEventListener('click', see, { once: true })
  links()[1].click()
  expect([taken, window.location.pathname]).toEqual([false, '/'])
})

test('a page put away in memory leaves React nothing to draw until it is back', async () => {
  await open('/')
  await searched(1)
  const prompt = document.querySelector('.prompt')
  expect(prompt).not.toBeNull()
  // The browser stops the timers of a page it puts away.
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  try {
    document.dispatchEvent(new Event('visibilitychange'))
    for (let i = 0; i < 5; i++) await new Promise((r) => setImmediate(r))
    expect(document.querySelector('.prompt')).toBe(prompt)
    vi.advanceTimersByTime(1)
    for (let i = 0; i < 5; i++) await new Promise((r) => setImmediate(r))
    expect(document.querySelector('.prompt')).not.toBe(prompt)
  } finally {
    vi.useRealTimers()
  }
})

test('nor does the search box, which loses the focus then', async () => {
  await open('/?q=ken pal')
  await searched(1)
  const box = document.querySelector<HTMLInputElement>('.searchbox input')!
  box.focus()
  const completed = () => document.querySelector('.ghost') !== null
  await vi.waitFor(() => expect(completed()).toBe(true))
  const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true)
  box.blur()
  await turn()
  expect(completed()).toBe(true)
  hidden.mockRestore()
  box.focus()
  box.blur()
  await turn()
  expect(completed()).toBe(false)
})

test('the feedback question is as it was left, also two entries back', async () => {
  localStorage.clear()
  vi.stubGlobal(
    'IntersectionObserver',
    class {
      observe() {}
      disconnect() {}
    },
  )
  await open('/?q=slumber')
  await searched(1)
  document.querySelector('main .result a[target="_blank"]')!.dispatchEvent(new MouseEvent('auxclick', { bubbles: true, button: 1 }))
  document.dispatchEvent(new Event('visibilitychange'))
  await turn()
  expect(document.querySelector('.ask')).not.toBeNull()
  await openProject(0)
  await vi.waitFor(() => expect(titles()).toHaveLength(3))
  document.querySelector<HTMLElement>('.result .people button, .result .people a')!.click()
  await searched(2)
  expect(document.querySelector('.ask')).toBeNull()
  await go(-2)
  expect(window.location.search).toBe('?q=slumber')
  expect(document.querySelector('.ask')).not.toBeNull()
})

// Gives the pager room for so many numbers. happy-dom lays nothing out.
function room(numbers: number) {
  const style = document.head.appendChild(document.createElement('style'))
  style.textContent = '.pager, .pager * { column-gap: 0px; margin: 0px }'
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(10 * (numbers + 2))
  vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockReturnValue(10)
  return style
}

test('on Back the page numbers fit their row before the page is scrolled', async () => {
  // Two of the three.
  const style = room(2)
  await open('/?q=insomnia&page=3')
  await searched(1)
  const numbers = () => document.querySelectorAll('.numbers > *').length
  const fit = numbers()
  await openProject(0)
  const drawn: number[] = []
  vi.spyOn(window, 'scrollTo').mockImplementation(() => void drawn.push(numbers()))
  await go(-1)
  style.remove()
  expect(drawn).toEqual([fit, fit])
  expect(fit).toBe(2)
})

// A search's answer with so many matches, and weaker ones if it asks for them.
const found = (url: string, total: number): SearchResponse => ({
  ...answer(url.replace('&all=1', '')),
  total: url.includes('all=1') ? total + 100 : total,
  weaker: 100,
})
const button = (label: string) => [...document.querySelectorAll<HTMLElement>('main button')].find((b) => b.textContent === label)!

test('the weaker matches are shown where the visitor is, and the pager marks where they begin', async () => {
  const style = room(9)
  await open('/?q=yoga&page=2')
  await searched(1, false)
  last().answer(found(last().url, 40))
  await vi.waitFor(() => expect(button('100 weaker matches')).toBeTruthy())
  const weaker = () => [...document.querySelectorAll('.numbers .weaker')].map((el) => el.textContent)
  expect(weaker()).toEqual([])
  window.scrollTo(0, 2300)
  button('100 weaker matches').click()
  await searched(2, false)
  last().answer(found(last().url, 40))
  await vi.waitFor(() => expect(weaker()).toEqual(['3', '4', '5']))
  expect(document.querySelector('.numbers .ends')!.textContent).toBe('3')
  expect([window.location.search, window.scrollY]).toEqual(['?q=yoga&all=1&page=2', 2300])
  button('Leave them out').click()
  await searched(3, false)
  last().answer(found(last().url, 40))
  await vi.waitFor(() => expect(weaker()).toEqual([]))
  expect(window.scrollY).toBe(2300)
  // Another page is still shown from its top.
  document.querySelector<HTMLElement>('.pager a[rel=prev]')!.click()
  await searched(4, false)
  last().answer(found(last().url, 40))
  await vi.waitFor(() => expect(window.scrollY).toBe(0))
  style.remove()
})

test('where the matches fill their last page, the weaker ones are shown on the next, from its top', async () => {
  await open('/?q=pilates&page=2')
  await searched(1, false)
  last().answer(found(last().url, 60))
  await vi.waitFor(() => expect(button('100 weaker matches')).toBeTruthy())
  window.scrollTo(0, 2300)
  button('100 weaker matches').click()
  await searched(2, false)
  last().answer(found(last().url, 60))
  await vi.waitFor(() => expect(window.scrollY).toBe(0))
  expect(window.location.search).toBe('?q=pilates&all=1&page=3')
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
  type('Summer grants').click()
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

// An answer with these results, by number, and those on screen.
const page = (numbers: number[]): SearchResponse => ({
  ...answer(''),
  results: numbers.map((n) => ({ ...projects[n % projects.length], id: `p${n}`, share: n, named: [] })),
})
const results = () => [...document.querySelectorAll('main .result')]
const numbers = () => results().map((r) => Number(r.querySelector('h2 a')!.getAttribute('href')!.slice(3)))
const run = (from: number, to: number) => Array.from({ length: to - from }, (_, i) => from + i)
const source = () => type('Summer grants').click()
// Holds the page's frames until they are drawn.
function frames() {
  const waiting = new Map<number, () => void>()
  let n = 0
  vi.stubGlobal('requestAnimationFrame', (draw: () => void) => (waiting.set(++n, draw), n))
  vi.stubGlobal('cancelAnimationFrame', (id: number) => waiting.delete(id))
  return () => {
    const due = [...waiting.values()]
    waiting.clear()
    for (const draw of due) draw()
  }
}

test('an answer’s first results are shown before the rest, which come once they are', async () => {
  const draw = frames()
  await open('/?q=tides')
  await searched(1, false)
  last().answer(page(run(0, 30)))
  await vi.waitFor(() => expect(numbers()).toEqual(run(0, 6)))
  // What follows the results stays under where the rest will be.
  const rest = () => document.querySelector('main .rest')
  const pager = document.querySelector('.pager')!
  expect(rest()!.previousElementSibling).toBe(results()[5])
  expect(rest()!.compareDocumentPosition(pager) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  const first = results()
  await new Promise((r) => setTimeout(r, 50))
  expect(results()).toEqual(first)
  draw()
  await vi.waitFor(() => expect(numbers()).toEqual(run(0, 30)))
  expect(results().slice(0, 6)).toEqual(first)
  expect([rest(), document.querySelector('.pager')]).toEqual([null, pager])

  // The next answer, some of which is on screen already and stays as it is.
  const stays = results()[20]
  stays.querySelector('a')!.focus()
  source()
  await searched(2, false)
  last().answer(page([...run(50, 70), 20, ...run(70, 79)]))
  await vi.waitFor(() => expect(numbers()).toEqual([...run(50, 56), 20]))
  expect(rest()!.nextElementSibling).toBe(stays)
  expect(stays.contains(document.activeElement)).toBe(true)
  // Another comes before the rest of that one.
  source()
  await searched(3, false)
  last().answer(page(run(100, 130)))
  await vi.waitFor(() => expect(numbers()).toEqual(run(100, 106)))
  draw()
  await vi.waitFor(() => expect(numbers()).toEqual(run(100, 130)))
})

test('the results come all at once on Back, in a tab in the background, and while a menu is open', async () => {
  const draw = frames()
  await open('/?q=comets')
  await searched(1, false)
  last().answer(page(run(0, 30)))
  await vi.waitFor(() => expect(numbers()).toEqual(run(0, 6)))
  // The tab went to the background meanwhile, so its frame never comes.
  await vi.waitFor(() => expect(numbers()).toEqual(run(0, 30)), 2000)
  next()
  await searched(2, false)
  last().answer(page(run(30, 60)))
  await vi.waitFor(() => expect(numbers()).toEqual(run(30, 36)))

  const seen: number[] = []
  const watch = new MutationObserver(() => seen.push(results().length))
  watch.observe(document.querySelector('main')!, { childList: true })
  // Back before the rest of page 2 are drawn.
  await go(-1)
  expect(numbers()).toEqual(run(0, 30))
  await searched(3, false)
  last().answer(page(run(0, 30)))
  await turn()

  const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true)
  source()
  await searched(4, false)
  last().answer(page(run(100, 130)))
  await vi.waitFor(() => expect(numbers()).toEqual(run(100, 130)))
  hidden.mockRestore()

  menu('field').click()
  await vi.waitFor(() => expect(dropdown()).not.toBeNull())
  source()
  await searched(5, false)
  last().answer(page(run(200, 230)))
  await vi.waitFor(() => expect(numbers()).toEqual(run(200, 230)))
  watch.disconnect()
  expect(new Set(seen)).toEqual(new Set([30]))
  draw()
})

const options = () => [...document.querySelectorAll<HTMLElement>(':is(.sidebar, .dropdown) .option')]
const option = (name: string) => options().find((o) => o.querySelector('.name')!.textContent === name)!
const act = (name: string) => [...document.querySelectorAll<HTMLElement>('.sidebar .act')].find((b) => b.textContent === name)
const program = () => document.querySelector('.program')

test('beside the results each filter says how many projects it leaves, and the fields with the most are listed', async () => {
  width(1280)
  await open('/?q=tides')
  await searched(1, false)
  expect(document.querySelectorAll('.tagline')).toHaveLength(1)
  // No order of the fields is known before an answer.
  expect(options()).toHaveLength(6)
  const counts = { sources: { surg: 1204, leopold: 0 }, disciplines: { music: 3, history: 20 } }
  last().answer({ ...answer(last().url), counts })
  await vi.waitFor(() => expect(option('History')).toBeDefined())
  expect(option('Summer grants').textContent).toBe('Summer grants1,204')
  expect(option('Leopold history fellows').className).toContain('zero')
  expect(
    options()
      .slice(6, 8)
      .map((o) => o.textContent),
  ).toEqual(['History20', 'Music3'])
  expect(options()).toHaveLength(6 + 9)

  option('Music').click()
  await searched(2)
  option('Summer grants').click()
  await searched(3)
  expect(asked()[2][0]).toBe('?q=tides&source=surg&discipline=music&n=30&offset=0')
  expect(option('Music').getAttribute('aria-checked')).toBe('true')
  act('Clear filters')!.click()
  await searched(4)
  expect(asked()[3][0]).toBe('?q=tides&n=30&offset=0')
  expect(act('Clear filters')).toBeUndefined()
})

test('every field is listed by area, whose name chooses them all', async () => {
  width(1280)
  await open('/?q=tides')
  await searched(1)
  act('All 37 fields')!.click()
  await vi.waitFor(() => expect(options().length).toBeGreaterThan(6 + 37))
  option('Humanities').click()
  await searched(2)
  expect(asked()[1][0]).toBe('?q=tides&discipline=humanities&n=30&offset=0')
  option('History').click()
  await searched(3)
  expect(option('Humanities').getAttribute('aria-checked')).toBe('mixed')
  option('Humanities').click()
  await searched(4)
  expect(asked()[3][0]).toBe('?q=tides&discipline=humanities&n=30&offset=0')
})

test('over the results each menu says what is chosen in it', async () => {
  await open('/?q=tides&from=2015')
  await searched(1)
  expect([menu('years').textContent, menu('field').textContent]).toEqual(['Since 2015', 'Field'])
  menu('field').click()
  await turn()
  option('History').click()
  await searched(2)
  expect(menu('field').textContent).toBe('History')
  option('Music').click()
  await searched(3)
  expect(menu('field').textContent).toBe('History+1')
  expect(menu('field').getAttribute('aria-label')).toBe('Field: History and 1 more')
  expect(asked()[2][0]).toBe('?q=tides&from=2015&discipline=history&discipline=music&n=30&offset=0')
  dropdown()!.querySelector<HTMLElement>('.reset')!.click()
  await searched(4)
  expect(menu('field').textContent).toBe('Field')
})

test('a menu closes on a press outside it and on Escape, and only one is open', async () => {
  await open('/?q=tides')
  await searched(1)
  const press = (el: Element) => el.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
  menu('years').click()
  await vi.waitFor(() => expect(dropdown()!.querySelectorAll('select')).toHaveLength(2))
  press(dropdown()!.querySelector('select')!)
  await turn()
  expect(dropdown()).not.toBeNull()
  menu('field').click()
  await vi.waitFor(() => expect(options().length).toBeGreaterThan(37))
  expect(document.querySelectorAll('.dropdown')).toHaveLength(1)
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
  await vi.waitFor(() => expect(dropdown()).toBeNull())
  expect(document.activeElement).toBe(menu('field'))
  menu('field').click()
  await vi.waitFor(() => expect(dropdown()).not.toBeNull())
  press(document.querySelector('main')!)
  await vi.waitFor(() => expect(dropdown()).toBeNull())
})

test('the types chosen come first, and the row goes back to them when one is', async () => {
  const names = () => [...document.querySelectorAll('.types .chip')].map((c) => c.textContent)
  const row = () => document.querySelector('.types')!
  await open('/?q=tides')
  await searched(1)
  expect(names()).toEqual(['Theses', 'Expo', 'Summer grants', 'School-year grants', 'Papers', 'Leopold'])
  row().scrollLeft = 200
  type('Journal papers').click()
  await searched(2)
  expect(names().slice(0, 2)).toEqual(['Papers', 'Theses'])
  expect(row().scrollLeft).toBe(0)
  row().scrollLeft = 50
  type('Journal papers').click()
  await searched(3)
  expect(names()[0]).toBe('Theses')
  expect(row().scrollLeft).toBe(50)
})

test('the count says what the site is where nothing else does, until words are searched for', async () => {
  const count = () => document.querySelector('.tally .notice')!.textContent
  await open('/')
  await searched(1)
  expect(count()).toBe('90 Northwestern undergraduate research projects')
  expect(document.querySelector('.tagline')).toBeNull()
  root.unmount()
  root = createRoot(document.getElementById('root')!)
  await open('/?q=tides')
  await searched(2)
  expect(count()).toBe('90 results')
  root.unmount()
  root = createRoot(document.getElementById('root')!)
  width(1280)
  await open('/')
  await searched(3)
  expect(count()).toBe('90 projects')
  expect(document.querySelectorAll('.tagline')).toHaveLength(1)
})

test('results all of one program say what it is', async () => {
  await open('/?source=surg&source=ay_urg')
  await searched(1)
  expect(program()).toBeNull()
  type('Summer grants').click()
  await searched(2)
  expect(program()!.textContent).toMatch(/^Academic Year Undergraduate Research Grants .* school year\.$/)
})

test('there is one way to give feedback, wherever the filters are', async () => {
  for (const w of [800, 1000, 1280]) {
    width(w)
    await open('/?q=tides')
    expect([...document.querySelectorAll('.feedback-open')].map((b) => b.closest('.sidebar') !== null)).toEqual([w === 1000])
    root.unmount()
    root = createRoot(document.getElementById('root')!)
  }
})
