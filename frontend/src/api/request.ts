import { visitHeaders } from '../telemetry.ts'

// What keeps a request from its answer: it is taking long; none came and it
// is being sent again; it no longer is, until the browser comes back online or
// the visitor asks; or the server answered with an error, which load leaves to
// its caller to find.
export type Trouble = 'slow' | 'retrying' | 'stopped' | 'broken'

// When a request is said to be taking long. Slow 3G answers in about 3 s.
const SLOW_MS = 5_000
// How long a try goes without a byte arriving before it is given up as dead.
// A server that is only slow can't be told from that, so each try waits twice
// as long as the one before, up to MAX_STALL_MS, and one that is receiving is
// left to finish however long it takes.
const STALL_MS = 15_000
const MAX_STALL_MS = 60_000
// The pause before a request is sent again, doubled each time up to
// MAX_PAUSE_MS, and for how long it is sent again: about twice as long as the
// server takes to start. That is at most twelve requests where each fails at
// once, but three where they stall, which may be a server with too much to do.
const PAUSE_MS = 1_000
const MAX_PAUSE_MS = 16_000
const KEEP_ON_MS = 60_000

// What Railway's and Cloudflare's proxies answer when they can't reach the
// server, as while it restarts on a deploy.
const UNREACHED = [502, 503, 504, 520, 521, 522, 523, 524]

// A URL's response, asked for again while the server can't be reached, with
// headers made anew each time. Tells onTrouble how that goes. It rejects only
// on an abort, which the caller checks for itself.
export async function load(
  url: string,
  signal: AbortSignal,
  onTrouble: (trouble: Trouble) => void,
  headers: () => Record<string, string> = () => ({}),
) {
  let since = Date.now()
  let failures = 0
  // Ends the try or the pause under way.
  let turn = new AbortController()
  const abort = () => turn.abort(signal.reason)
  // Whatever was sent before is lost, and earlier failures say nothing of now.
  const online = () => {
    since = Date.now()
    failures = 0
    turn.abort(new Error(`${url} was cut off`))
  }
  const slow = setTimeout(onTrouble, SLOW_MS, 'slow')
  signal.addEventListener('abort', abort)
  window.addEventListener('online', online)
  try {
    for (;;) {
      try {
        turn = new AbortController()
        return await get(url, turn, headers(), Math.min(STALL_MS * 2 ** failures, MAX_STALL_MS))
      } catch (e) {
        signal.throwIfAborted()
        console.error(e)
      }
      clearTimeout(slow)
      do {
        turn = new AbortController()
        const stopped = Date.now() - since > KEEP_ON_MS
        onTrouble(stopped ? 'stopped' : 'retrying')
        // Shortened at random, by up to half, so that pages that failed
        // together don't all ask a server at once as it comes back.
        const ms = Math.min(PAUSE_MS * 2 ** failures, MAX_PAUSE_MS) * (1 - Math.random() / 2)
        await pause(stopped ? null : ms, turn.signal)
        signal.throwIfAborted()
      } while (turn.signal.aborted)
      failures++
    }
  } finally {
    clearTimeout(slow)
    signal.removeEventListener('abort', abort)
    window.removeEventListener('online', online)
  }
}

// One try at a response, given once all of it is here, so that a connection
// lost partway fails here too, apart from errors in our own code.
async function get(url: string, turn: AbortController, headers: Record<string, string>, stall: number) {
  const stalled = () => turn.abort(new Error(`${url} stalled`))
  let timer = setTimeout(stalled, stall)
  try {
    const resp = await fetch(url, { signal: turn.signal, headers: { ...visitHeaders(), ...headers } })
    if (UNREACHED.includes(resp.status)) throw new Error(`${url} returned ${resp.status}`)
    const reader = resp.body!.getReader()
    const parts: BlobPart[] = []
    for (;;) {
      clearTimeout(timer)
      timer = setTimeout(stalled, stall)
      const { done, value } = await reader.read()
      if (done) return new Response(new Blob(parts), resp)
      parts.push(value)
    }
  } finally {
    clearTimeout(timer)
  }
}

// Waits ms, or without end for null, or until the signal aborts.
function pause(ms: number | null, signal: AbortSignal) {
  return new Promise<void>((resolve) => {
    const timer = ms === null ? undefined : setTimeout(resolve, ms)
    signal.addEventListener('abort', () => {
      clearTimeout(timer)
      resolve()
    })
  })
}
