import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { load, send, type Trouble } from './request.ts'

vi.mock('../telemetry.ts', () => ({ visitHeaders: () => ({ 'X-Visit': 'v' }) }))

// How one fetch goes: a status, a lost connection, or a body whose parts each
// arrive after so many ms, which null never ends.
type Fate = number | 'lost' | (number | null)[]
let fates: (i: number) => Fate
let sent: { at: number; headers: Record<string, string> }[]
let start: number
// The reading of an answer's text, which in Node 26 takes turns of the event
// loop that a faked clock doesn't give it.
let reading: Promise<unknown> | undefined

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
  reading = undefined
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
  const got: { text?: string; status?: number; at?: number; seq?: string; error?: unknown } = {}
  load('/api', controller.signal, (t) => told.push([Date.now() - start, t]), headers).then(
    ({ resp, headers }) => {
      const answer = { at: Date.now() - start, status: resp.status, seq: headers['X-Seq'] }
      reading = resp.text().then((text) => Object.assign(got, answer, { text }))
    },
    (error) => Object.assign(got, { error }),
  )
  return { controller, told, got }
}
const pass = async (ms: number) => {
  await vi.advanceTimersByTimeAsync(ms)
  await reading
}
const times = () => sent.map((s) => s.at)

test('an answer is given whole, from one request', async () => {
  const { told, got } = begin(() => [100, 10, 10, 10])
  await pass(120_000)
  expect(got).toEqual({ at: 130, status: 200, seq: undefined, text: '012' })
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
  const { told, got } = begin(
    (i) => (i === 0 ? fate : [50, 10]),
    () => ({ 'X-Seq': String(++n) }),
  )
  await pass(5_000)
  expect(got).toMatchObject({ at: 1060, seq: '2', text: '0' })
  expect(sent.map((s) => s.headers)).toEqual([
    { 'X-Visit': 'v', 'X-Seq': '1' },
    { 'X-Visit': 'v', 'X-Seq': '2' },
  ])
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

// Sends a request as early.ts does, a while before the app loads the same.
async function beginEarly(fate: (i: number) => Fate) {
  fates = fate
  const early = (window.early = send('/api', { 'X-Seq': '1' }))
  early.answer.catch(() => {})
  await pass(1_000)
  let n = 1
  return { early, ...begin(fate, () => ({ 'X-Seq': String(++n) })) }
}
const seqs = () => sent.map((s) => s.headers['X-Seq'])

test.each<[string, Fate, number]>([
  ['has come', [50, 10], 1_000],
  ['is on its way', [1_500, 10], 1_510],
])('an early request is the first try, when its answer %s', async (_, fate, at) => {
  const { got, told } = await beginEarly(() => fate)
  await pass(120_000)
  expect(got).toMatchObject({ at, seq: '1', text: '0' })
  expect(sent).toEqual([{ at: 0, headers: { 'X-Visit': 'v', 'X-Seq': '1' } }])
  expect(told).toEqual([])
})

test.each<Fate>(['lost', 502])('after an early request met a %s it asks again, with new headers', async (fate) => {
  const { got, told } = await beginEarly((i) => (i === 0 ? fate : [50, 10]))
  await pass(5_000)
  expect(got).toMatchObject({ at: 2_060, seq: '2', text: '0' })
  expect(seqs()).toEqual(['1', '2'])
  expect(told).toEqual([[1_000, 'retrying']])
})

test('an early request that stalls is asked for again', async () => {
  const { got } = await beginEarly((i) => (i === 0 ? [50, 10, null] : [50, 10]))
  await pass(60_000)
  // 15 s from when it is taken over, and a pause of 1 s.
  expect(times()).toEqual([0, 17_000])
  expect(got).toMatchObject({ seq: '2', text: '0' })
})

test('an abort ends an early request', async () => {
  const { early, controller, got } = await beginEarly(() => [null])
  const { signal } = early.turn
  controller.abort()
  expect(signal.aborted).toBe(true)
  await pass(3_600_000)
  expect(got.error).toBe(controller.signal.reason)
  expect(sent).toHaveLength(1)
  expect(vi.getTimerCount()).toBe(0)
})

test('an early request for another URL is ended, and not given', async () => {
  fates = (i) => (i === 0 ? [50, 10] : [50, 10, 10])
  const early = (window.early = send('/api?q=before', { 'X-Seq': '1' }))
  early.answer.catch(() => {})
  const { got } = begin(fates, () => ({ 'X-Seq': '2' }))
  await pass(5_000)
  expect(early.turn.signal.aborted).toBe(true)
  await expect(early.answer).rejects.toThrow('no longer wanted')
  expect(got).toMatchObject({ seq: '2', text: '01' })
  expect(seqs()).toEqual(['1', '2'])
})

test('only the first request can have the early one', async () => {
  const { got } = await beginEarly(() => [50, 10])
  await pass(100)
  expect(got.seq).toBe('1')
  const later = begin(
    () => [50, 10],
    () => ({ 'X-Seq': '2' }),
  )
  await pass(100)
  expect(later.got.seq).toBe('2')
})
