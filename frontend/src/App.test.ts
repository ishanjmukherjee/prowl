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

type Sent = { url: string; headers: Record<string, string>; answer: (body: SearchResponse | number) => void }
let sent: Sent[]
// The projects asked for, answered at once unless they are held.
let pages: { number: string; answer: (status?: number) => void }[]
let held: boolean
// The app's script as the server names it, and what it was sent of feedback.
let app: string
let answers: object[]
// Whether the visitor points with a finger.
let coarse: boolean
let root: Root

// Every page of every search has other results.
function answer(url: string): SearchResponse {
  const at = [...url].reduce((sum, c) => sum + c.charCodeAt(0), 0)
  const results = [0, 1, 2].map((i) => ({ ...projects[(at + i) % projects.length], named: [] }))
  return { results, total: 90, weaker: 0, disciplines: [], empty: [], filed: null, read: [] }
}
const likeIt = (number: string) => projects.filter((p) => String(p.share) !== number).slice(0, 2)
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
  coarse = false
  vi.stubGlobal('matchMedia', () => ({ matches: coarse }))
  vi.stubGlobal('fetch', (url: string, { headers, signal, body }: { headers: Record<string, string>; signal: AbortSignal; body?: string }) => {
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
    if (!url.startsWith('/api/search')) return new Promise(() => {}) // an event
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

// The first tag on a project's page, and the first discipline of a project like it.
const tag = () => document.querySelector<HTMLElement>('main .result a.tag')!
const filed = () => document.querySelector<HTMLElement>('main .result ~ .result .filed a')!
const chosen = () => [...document.querySelectorAll('.sources [aria-pressed=true]')].map((c) => c.textContent)

test('a tag on a project’s page shows its search in place, as the page it links to', async () => {
  await open(`/p/${projects[0].share}`)
  await vi.waitFor(() => expect(titles()).toHaveLength(3))
  window.scrollTo(0, 300)
  const href = tag().getAttribute('href')!
  tag().click()
  // It is asked for before the page is drawn.
  expect(sent).toHaveLength(1)
  await searched(1)
  expect(window.location.pathname + window.location.search).toBe(href)
  expect(titles()).toEqual(answer(last().url).results.map((p) => p.title))
  expect([window.scrollY, document.title, chosen().length]).toEqual([0, 'Prowl', 1])
  expect(document.activeElement).toBe(document.querySelector('.searchbox input'))
  expect(asked()).toEqual([[`${href.slice(1)}&n=30&offset=0`, 'filter', '1', undefined]])
  expect(pages).toHaveLength(1)
})

test('a tag or a name tapped on a phone leaves the search box alone, whose focus would open the keyboard', async () => {
  coarse = true
  await open(`/p/${projects[0].share}`)
  const name = () => document.querySelector<HTMLElement>('main .result a.name')!
  for (const link of [tag, name]) {
    await vi.waitFor(() => expect(titles()).toHaveLength(3))
    link().click()
    await turn()
    expect(window.location.pathname).toBe('/')
    expect(document.activeElement).toBe(document.querySelector('main'))
    await go(-1)
  }
  // Typing goes on in the box.
  const box = () => document.querySelector<HTMLInputElement>('.searchbox input')!
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(box(), 's')
  box().dispatchEvent(new Event('input', { bubbles: true }))
  await turn()
  expect([window.location.pathname, box().value]).toEqual(['/', 's'])
  expect(document.activeElement).toBe(box())
})

test('Back from a tag’s search shows the project as it was left, and Forward the results, and neither asks', async () => {
  await open('/?q=doze')
  await searched(1)
  await openProject(0)
  const { pathname } = window.location
  window.scrollTo(0, 1300)
  filed().click()
  await searched(2)
  expect(window.location.search).toMatch(/^\?discipline=/)
  const found = titles()
  window.scrollTo(0, 2300)
  await go(-1)
  expect([window.location.pathname, titles().length, window.scrollY]).toEqual([pathname, 3, 1300])
  await go(1)
  expect([titles(), window.scrollY]).toEqual([found, 2300])
  await go(-2)
  expect(window.location.search).toBe('?q=doze')
  await new Promise((r) => setTimeout(r, 20))
  expect([sent.length, pages.length]).toEqual([2, 1])
  expect(asked()[1].slice(1)).toEqual(['filter', '2', undefined])
})

test('Back before a tag’s search is answered shows the project, and a tag then its own search', async () => {
  await open(`/p/${projects[0].share}`)
  await vi.waitFor(() => expect(titles()).toHaveLength(3))
  tag().click()
  window.history.back()
  await turn()
  await turn()
  expect(titles()).toHaveLength(3)
  filed().click()
  await turn()
  await turn()
  const { url } = last()
  expect(url).toMatch(/\?discipline=/)
  // The first one's answer, come late, isn't shown.
  sent[0].answer(answer(sent[0].url))
  await turn()
  expect(titles()).toEqual([])
  await searched(sent.length)
  expect(titles()).toEqual(answer(url).results.map((p) => p.title))
})

test('a click that opens a tag elsewhere is left to the browser, as is any once the server has another app', async () => {
  vi.stubEnv('PROD', true)
  await open(`/p/${projects[0].share}`)
  await vi.waitFor(() => expect(titles()).toHaveLength(3))
  const { pathname } = window.location
  const taken: boolean[] = []
  const see = (e: Event) => {
    taken.push(e.defaultPrevented)
    e.preventDefault()
  }
  document.addEventListener('click', see)
  const click = (how: MouseEventInit) => tag().dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, ...how }))
  for (const how of [{ metaKey: true }, { ctrlKey: true }, { shiftKey: true }, { altKey: true }, { button: 1 }]) click(how)
  app = '/assets/index-new.js'
  await openProject(1)
  await vi.waitFor(() => expect(pages).toHaveLength(2))
  await go(-1)
  expect(window.location.pathname).toBe(pathname)
  click({})
  document.removeEventListener('click', see)
  // Among them the title's own click, which was taken.
  expect(taken).toEqual([false, false, false, false, false, true, false])
  expect(sent).toHaveLength(0)
})

test('the second click of a double click on a tag does nothing to the search it opened', async () => {
  await open(`/p/${projects[0].share}`)
  await vi.waitFor(() => expect(titles()).toHaveLength(3))
  const click = (el: Element, detail: number) => el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, detail }))
  click(tag(), 1)
  await turn()
  const chip = () => document.querySelector('.sources [aria-pressed=false]')!
  click(chip(), 2)
  await turn()
  expect(chosen()).toHaveLength(1)
  click(chip(), 1)
  await turn()
  expect(chosen()).toHaveLength(2)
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
  vi.stubGlobal('IntersectionObserver', class { observe() {} disconnect() {} })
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

test('the row of disciplines is as far along on Back as it was', async () => {
  await open('/?q=drowsy')
  await searched(1)
  document.querySelector('.rail')!.scrollLeft = 120
  await openProject(0)
  await go(-1)
  expect(document.querySelector('.rail')!.scrollLeft).toBe(120)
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
  vi.stubGlobal('IntersectionObserver', class { observe() {} disconnect() {} })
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

test('on Back the page numbers fit their row before the page is scrolled', async () => {
  // Room for two of the three numbers.
  const style = document.head.appendChild(document.createElement('style'))
  style.textContent = '.pager, .pager * { column-gap: 0px; margin: 0px }'
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(40)
  vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockReturnValue(10)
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
