import { afterEach, beforeEach, expect, test, vi } from 'vitest'

// The early script and the app are built apart, each with its own copy of the
// modules they share, so each is run here with the modules loaded anew.

let sent: { url: string; headers: Record<string, string>; priority?: string }[]
let stored: Map<string, string> | null

function open(path: string) {
  const location = new URL(path, 'https://prowl.nu')
  const storage = {
    getItem: (k: string) => stored!.get(k) ?? null,
    setItem: (k: string, v: string) => stored!.set(k, v),
    removeItem: (k: string) => stored!.delete(k),
  }
  const window = {
    location,
    get sessionStorage() {
      if (!stored) throw new Error('storage is blocked')
      return storage
    },
    get localStorage() {
      return this.sessionStorage
    },
  }
  vi.stubGlobal('window', window)
  vi.stubGlobal('location', location)
}

beforeEach(() => {
  sent = []
  stored = new Map()
  vi.stubGlobal('screen', { width: 1280, height: 800 })
  vi.stubGlobal('devicePixelRatio', 1)
  vi.stubGlobal('innerWidth', 1280)
  vi.stubGlobal('innerHeight', 720)
  vi.stubGlobal('document', { referrer: 'https://www.google.com/' })
  vi.stubGlobal('fetch', (url: string, { headers, priority }: { headers: Record<string, string>; priority?: string }) => {
    sent.push({ url, headers, priority })
    return Promise.resolve(new Response('{}'))
  })
})
afterEach(() => vi.unstubAllGlobals())

async function early() {
  vi.resetModules()
  await import('./early.ts')
}

// The app's first search, as useSearch sends it.
async function appSearch() {
  vi.resetModules()
  const { load } = await import('./api/request.ts')
  const { apiUrl, readUrl } = await import('./search/query.ts')
  const { searchHeaders } = await import('./telemetry.ts')
  // load listens for the browser coming back online.
  Object.assign(window, { addEventListener: () => {}, removeEventListener: () => {} })
  return load(apiUrl(readUrl()), new AbortController().signal, () => {}, () => searchHeaders('load'))
}

const PATHS = [
  '/',
  '/?q=sleep+and+memory',
  '/?q=%20caf%C3%A9%20%22a%20b%22&from=2015&to=1066&page=3&sort=recent&all=1&verbatim=1',
  '/?source=nurj&source=expo&source=none&area=social-sciences&discipline=biology&discipline=biology&discipline=none&page=x',
  `/?q=${'a'.repeat(2010)}`,
  '/?internal=1',
]

test.each([true, false])('the app opens on the early search, sent as its own would be (storage: %s)', async (storage) => {
  for (const path of PATHS) {
    sent = []
    stored = storage ? new Map() : null
    open(path)
    await appSearch()
    const [own] = sent

    sent = []
    stored = storage ? new Map() : null
    open(path)
    await early()
    const { headers } = await appSearch()
    expect(sent).toHaveLength(1)
    expect(sent[0].url).toBe(own.url)
    expect([own.priority, sent[0].priority]).toEqual([undefined, 'low'])
    expect(headers).toBe(sent[0].headers)
    const visit = headers['X-Visit']
    expect(visit).toBeTruthy()
    expect(headers).toEqual({ ...own.headers, 'X-Visit': visit })
    expect(headers).toMatchObject({ 'X-Seq': '1', 'X-Cause': 'load' })
    expect(headers['X-Internal']).toBe(storage && path === '/?internal=1' ? '1' : undefined)

    // The next is of the same visit, and numbered after it.
    const next = await appSearch()
    expect(next.headers).toMatchObject({ 'X-Visit': visit, 'X-Seq': '2' })
  }
})

test.each(['/p/12', '/p/12/'])('%s opens on its project, which is not numbered', async (path) => {
  open(path)
  await early()
  expect(sent).toEqual([{ url: '/api/project/12', headers: { 'X-Visit': expect.any(String), 'X-Client': expect.any(String) }, priority: 'low' }])
})

test.each(['/p/12', '/'])('%s is loaded again when it is shown as the browser kept it from before the app came', async (path) => {
  open(path)
  const reload = vi.fn<() => void>()
  Object.assign(window.location, { reload })
  await early()
  // How often it is loaded again when shown, with the server answering so.
  const show = async (persisted: boolean, health: () => Promise<Response>) => {
    reload.mockClear()
    vi.stubGlobal('fetch', health)
    await window.onpageshow!(Object.assign(new Event('pageshow'), { persisted }))
    return reload.mock.calls.length
  }
  const well = () => Promise.resolve(new Response('{}'))
  expect(await show(false, well)).toBe(0)
  expect(await show(true, () => Promise.reject(new Error('offline')))).toBe(0)
  expect(await show(true, () => Promise.resolve(new Response('error', { status: 502 })))).toBe(0)
  expect(await show(true, well)).toBe(1)
  await appSearch()
  expect(await show(true, well)).toBe(0)
})
