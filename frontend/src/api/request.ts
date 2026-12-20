import { visitHeaders } from '../telemetry.ts'

// A request that got no response, or one from a proxy that couldn't reach
// the server, as while it restarts on a deploy.
class Unreachable extends Error {}

// A fetch whose failure to get a response is told apart from errors thrown
// later, in our own code. The caller checks for an abort itself.
export async function get(url: string, signal: AbortSignal, headers: Record<string, string> = {}) {
  let resp: Response
  try {
    resp = await fetch(url, { signal, headers: { ...visitHeaders(), ...headers } })
  } catch (e) {
    throw new Unreachable(`${url} got no response`, { cause: e })
  }
  if ([502, 503, 504].includes(resp.status)) throw new Unreachable(`${url} returned ${resp.status}`)
  return resp
}

// What a failed request tells the visitor: only what is known, with the
// details in the console.
export function failure(e: unknown) {
  console.error(e)
  return e instanceof Unreachable ? 'Couldn’t connect. Try again in a moment.' : 'Something went wrong on our end.'
}
