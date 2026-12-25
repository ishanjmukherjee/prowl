import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { load, type Trouble } from './request.ts'

vi.mock('../telemetry.ts', () => ({ visitHeaders: () => ({ 'X-Visit': 'v' }) }))

// How one fetch goes: a status, a lost connection, or a body whose parts each
// arrive after so many ms, which null never ends.
type Fate = number | 'lost' | (number | null)[]
let fates: (i: number) => Fate
let sent: { at: number; headers: Record<string, string> }[]
let start: number

function fetched(_url: string, { signal, headers }: { signal: AbortSignal; headers: Record<string, string> }) {
  const fate = fates(sent.length)
  sent.push({ at: Date.now() - start, headers })
  return new Promise<Response>((resolve, reject) => {
    signal.addEventListener('abort', () => reject(signal.reason))
    if (fate === 'lost') return reject(new TypeError('Failed to fetch'))
    if (typeof fate === 'number') return resolve(new Response('{}', { status: fate }))
    const [first, ...rest] = fate
    if (first === null) return
    const arrive = async (c: ReadableStreamDefaultController<Uint8Array>) => {
      signal.addEventListener('abort', () => c.error(signal.reason))
      for (const [i, ms] of rest.entries()) {
        if (ms === null) return
        await new Promise((next) => setTimeout(next, ms))
        if (signal.aborted) return
        c.enqueue(new TextEncoder().encode(String(i)))
      }
      c.close()
    }
    setTimeout(() => resolve(new Response(new ReadableStream({ start: (c) => void arrive(c) }))), first)
  })
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.stubGlobal('window', new EventTarget())
  vi.stubGlobal('fetch', fetched)
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.spyOn(Math, 'random').mockReturnValue(0)
  sent = []
  start = Date.now()
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

// Loads with each fetch meeting its fate, noting the trouble told and when.
function begin(fate: (i: number) => Fate, headers?: () => Record<string, string>) {
  fates = fate
  const controller = new AbortController()
  const told: [number, Trouble][] = []
  const got: { text?: string; status?: number; at?: number; error?: unknown } = {}
  load('/api', controller.signal, (t) => told.push([Date.now() - start, t]), headers).then(
    async (resp) => Object.assign(got, { at: Date.now() - start, status: resp.status, text: await resp.text() }),
    (error) => Object.assign(got, { error }),
  )
  return { controller, told, got }
}
const pass = (ms: number) => vi.advanceTimersByTimeAsync(ms)
const times = () => sent.map((s) => s.at)

test('an answer is given whole, from one request', async () => {
  const { told, got } = begin(() => [100, 10, 10, 10])
  await pass(120_000)
  expect(got).toEqual({ at: 130, status: 200, text: '012' })
  expect(times()).toEqual([0])
  expect(told).toEqual([])
})

test.each([500, 404, 422, 429])('a %i is given, not asked for again', async (status) => {
  const { told, got } = begin(() => status)
  await pass(120_000)
  expect(got.status).toBe(status)
  expect(times()).toEqual([0])
  expect(told).toEqual([])
})

test.each<Fate>(['lost', 502, 503, 504, 522])('after a %s it asks again, with new headers', async (fate) => {
  let n = 0
  const { told, got } = begin((i) => (i === 0 ? fate : [50, 10]), () => ({ 'X-Seq': String(++n) }))
  await pass(5_000)
  expect(got).toMatchObject({ at: 1060, text: '0' })
  expect(sent.map((s) => s.headers)).toEqual([{ 'X-Visit': 'v', 'X-Seq': '1' }, { 'X-Visit': 'v', 'X-Seq': '2' }])
  expect(told).toEqual([[0, 'retrying']])
})

test('one that stalls, before its answer or partway through, is asked for again', async () => {
  const { told, got } = begin((i) => [[null], [50, 10, null], [50, 10]][i])
  await pass(60_000)
  // 15 s, a pause of 1 s, 30 s after the 60 ms it had, and a pause of 2 s.
  expect(times()).toEqual([0, 16_000, 48_060])
  expect(got.text).toBe('0')
  expect(told).toEqual([
    [5_000, 'slow'],
    [15_000, 'retrying'],
    [46_060, 'retrying'],
  ])
})

test('one that is slow but still arriving is waited for', async () => {
  const { told, got } = begin(() => [14_000, 14_000, 14_000, 14_000])
  await pass(120_000)
  expect(got).toMatchObject({ at: 56_000, text: '012' })
  expect(times()).toEqual([0])
  expect(told).toEqual([[5_000, 'slow']])
})

test('a server that takes up to a minute to answer is waited for in the end', async () => {
  const { got } = begin(() => [59_000, 10])
  await pass(120_000)
  expect(times()).toHaveLength(3)
  expect(got.text).toBe('0')
})

test.each([
  ['the longest', 0, 8],
  ['the shortest', 1 - 1e-9, 12],
])('an outage is given up on after a minute, with pauses at %s', async (_, random, requests) => {
  vi.spyOn(Math, 'random').mockReturnValue(random)
  const { told } = begin(() => 502)
  await pass(3_600_000)
  expect(sent).toHaveLength(requests)
  expect(told.at(-1)![1]).toBe('stopped')
  expect(told.at(-1)![0]).toBeGreaterThan(60_000)
  expect(told.at(-1)![0]).toBeLessThan(76_001)
})

test('a server that never answers is asked three times', async () => {
  const { told } = begin(() => [null])
  await pass(3_600_000)
  expect(times()).toEqual([0, 16_000, 48_000])
  expect(told.at(-1)).toEqual([108_000, 'stopped'])
})

test.each<[string, Fate, number]>([
  ['paused', 'lost', 20_000],
  ['stopped', 'lost', 3_600_000],
  ['waiting for an answer', [null], 5_500],
])('it asks again when the browser comes back online while %s', async (_, fate, ms) => {
  let up = false
  const { got, told } = begin(() => (up ? [50, 10] : fate))
  await pass(ms)
  up = true
  const before = sent.length
  window.dispatchEvent(new Event('online'))
  expect(sent).toHaveLength(before)
  await pass(2_000)
  expect(sent).toHaveLength(before + 1)
  expect(told.at(-1)![1]).toBe('retrying')
  expect(got).toMatchObject({ at: ms + 1_060, text: '0' })
})

test('coming back online starts the tries over', async () => {
  const { told } = begin(() => 'lost')
  await pass(3_600_000)
  sent = []
  window.dispatchEvent(new Event('online'))
  await pass(3_600_000)
  expect(times().map((t) => t - 3_600_000)).toEqual([1_000, 3_000, 7_000, 15_000, 31_000, 47_000, 63_000])
  expect(told.at(-1)).toEqual([3_663_000, 'stopped'])
})

test('an abort ends it, whether it is waiting for an answer or to ask again', async () => {
  for (const fate of ['lost', [null], [50, 10, null]] as Fate[]) {
    sent = []
    const { controller, got, told } = begin(() => fate)
    await pass(500)
    const before = told.length
    controller.abort()
    await pass(0)
    expect(got.error).toBe(controller.signal.reason)
    window.dispatchEvent(new Event('online'))
    await pass(3_600_000)
    expect(sent).toHaveLength(1)
    expect(told).toHaveLength(before)
    expect(vi.getTimerCount()).toBe(0)
  }
})
