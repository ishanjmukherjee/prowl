import { useCallback, useEffect, useState } from 'react'
import { randomId } from '../storage.ts'
import { type AskCause } from '../telemetry.ts'
import { type Found } from './answers.ts'

// What this browser remembers of the feedback question, in localStorage:
// when it last saw the question, and whether it has given feedback, by the
// question or by the form. The question is put again only to one that has
// given none, and not within ASK_AGAIN_MS of the last time.
const ASK_AGAIN_MS = 12 * 7 * 24 * 60 * 60 * 1000
// How long a search's results are on screen before the question is put.
const ASK_WAIT_MS = 20000

function readAsked(): { at: number; answered: boolean } | null {
  try {
    const a = JSON.parse(window.localStorage.getItem('asked') || 'null')
    return typeof a?.at === 'number' ? { at: a.at, answered: a.answered === true } : null
  } catch (e) {
    // Unreadable as JSON, it is as if never asked; a browser that refuses
    // storage is treated as just asked, since it would otherwise be asked
    // on every page.
    return e instanceof SyntaxError ? null : { at: Date.now(), answered: false }
  }
}

function mayAsk() {
  const asked = readAsked()
  return !asked || (!asked.answered && Date.now() - asked.at > ASK_AGAIN_MS)
}

export function noteAsked(answered: boolean) {
  try {
    const was = readAsked()?.answered ?? false
    window.localStorage.setItem('asked', JSON.stringify({ at: Date.now(), answered: answered || was }))
  } catch {
    // Not remembered.
  }
}

// The feedback question as the search page puts it: why and where among the
// results, the response it starts, whether it has come into view, and how far
// the visitor has got with it.
export type Asking = {
  cause: AskCause
  slot: number // the results before it
  response: string
  found: Found | null
  text: string
  seen: boolean
  state: 'asking' | 'writing' | 'sending' | 'failed' | 'sent' | 'closed'
}

// Where among the results the question goes: before the first that starts
// below the window, so that nothing being read moves; after them all if
// every one is in view.
function askSlot() {
  const results = [...document.querySelectorAll('main .result')]
  const below = results.findIndex((el) => el.getBoundingClientRect().top > window.innerHeight)
  return below === -1 ? results.length : below
}

// Puts the feedback question to a visitor, once, at a pause in their
// search: when they come back from a link they followed out of a result, or
// when a query's results (ready, numbered seq) have been on screen for
// ASK_WAIT_MS. Never on arrival or while they type, and not at all to a
// browser that mayAsk rules out. One already put is taken up as it was left.
export function useAsk(ready: boolean, seq: number, left: Asking | null = null) {
  const [may] = useState(mayAsk)
  // One left while it was sent can be sent again: nothing here hears how that went.
  const [asking, setAsking] = useState(left?.state === 'sending' ? { ...left, state: 'writing' as const } : left)
  const waiting = may && !asking
  const put = useCallback((cause: AskCause) => {
    const fresh: Asking = { cause, slot: askSlot(), response: randomId(), found: null, text: '', seen: false, state: 'asking' }
    setAsking((a) => a ?? fresh)
  }, [])
  useEffect(() => {
    if (!waiting || !ready) return
    const timer = setTimeout(() => put('wait'), ASK_WAIT_MS)
    return () => clearTimeout(timer)
  }, [waiting, ready, seq, put])
  useEffect(() => {
    if (!waiting) return
    let followed = false
    const click = (e: MouseEvent) => {
      if ((e.target as Element).closest?.('.result a[target="_blank"]')) followed = true
    }
    const back = () => {
      if (followed && !document.hidden) put('back')
    }
    document.addEventListener('click', click)
    document.addEventListener('auxclick', click)
    document.addEventListener('visibilitychange', back)
    return () => {
      document.removeEventListener('click', click)
      document.removeEventListener('auxclick', click)
      document.removeEventListener('visibilitychange', back)
    }
  }, [waiting, put])
  const change = useCallback((edit: Partial<Asking>) => setAsking((a) => a && { ...a, ...edit }), [])
  return [asking, change] as const
}
