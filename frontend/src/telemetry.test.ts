import { afterEach, expect, test, vi } from 'vitest'

// telemetry.ts reads the browser once, as it loads, so each check loads it
// afresh in a browser made of the parts it reads.
async function load(url: string, { webdriver = false, stored = {} as Record<string, string>, refuses = false } = {}) {
  const { hostname, search } = new URL(url)
  const refuse = () => {
    throw new Error('refused')
  }
  const localStorage = {
    getItem: (key: string) => (refuses ? refuse() : (stored[key] ?? null)),
    setItem: (key: string, value: string) => (refuses ? refuse() : (stored[key] = value)),
    removeItem: (key: string) => (refuses ? refuse() : delete stored[key]),
  }
  vi.resetModules()
  vi.stubGlobal('window', { location: { hostname, search }, localStorage })
  vi.stubGlobal('navigator', { webdriver, language: 'en-US' })
  vi.stubGlobal('document', { referrer: '' })
  vi.stubGlobal('screen', { width: 1440, height: 900 })
  vi.stubGlobal('devicePixelRatio', 2)
  vi.stubGlobal('innerWidth', 1440)
  vi.stubGlobal('innerHeight', 800)
  return import('./telemetry.ts')
}

afterEach(() => vi.unstubAllGlobals())

test('a visitor is not internal', async () => {
  const { internal, visitHeaders } = await load('https://prowl.nu/?q=coral')
  expect(internal).toBe(false)
  expect(visitHeaders()).not.toHaveProperty('X-Internal')
})

test('a browser a program drives says so, and is not taken for our own', async () => {
  const { internal, clientInfo } = await load('https://prowl.nu/?q=coral', { webdriver: true })
  expect(internal).toBe(false)
  expect(new URLSearchParams(clientInfo).get('auto')).toBe('1')
  expect(new URLSearchParams((await load('https://prowl.nu/')).clientInfo).has('auto')).toBe(false)
})

test('a page served from this machine is internal', async () => {
  for (const url of ['http://localhost:5173/', 'http://127.0.0.1:8000/', 'http://[::1]:8000/'])
    expect((await load(url)).internal).toBe(true)
})

test('internal=1 marks a browser until internal=0', async () => {
  const stored = {}
  expect((await load('https://prowl.nu/p/12?internal=1', { stored })).internal).toBe(true)
  expect((await load('https://prowl.nu/', { stored })).internal).toBe(true)
  expect((await load('https://prowl.nu/?internal=0', { stored })).internal).toBe(false)
  expect((await load('https://prowl.nu/', { stored })).internal).toBe(false)
})

test('internal=1 marks the page where storage is refused', async () => {
  expect((await load('https://prowl.nu/?internal=1', { refuses: true })).internal).toBe(true)
  expect((await load('https://prowl.nu/', { refuses: true })).internal).toBe(false)
})
