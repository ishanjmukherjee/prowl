import { useCallback, useEffect, useRef, useState } from 'react'
import { type Answers, here, sendFeedback } from './answers.ts'

// How long after a keystroke what was typed is sent.
export const SAVE_AFTER_MS = 600

// Sends a response's answers as they are given, and says how that stands:
// a tapped answer at once, typing SAVE_AFTER_MS after its last keystroke,
// and whatever is waiting when the page is left, by when the address may
// already be the next page's. The cue is 'saving' from a
// change until the backend has stored the latest of them, then 'saved'; or
// 'unsaved' if it could not, in which case those answers go with the next.
export function useSaving(response: string | undefined) {
  const [cue, setCue] = useState<'none' | 'saving' | 'saved' | 'unsaved'>('none')
  const waiting = useRef<Answers>({})
  const timer = useRef<number | undefined>(undefined)
  const changes = useRef(0)
  const flush = useCallback(async () => {
    window.clearTimeout(timer.current)
    const part = waiting.current
    if (!response || !Object.keys(part).length) return true
    waiting.current = {}
    const mine = changes.current
    const stored = await sendFeedback(response, part)
    if (!stored) waiting.current = { ...part, ...waiting.current }
    if (mine === changes.current) setCue(stored ? 'saved' : 'unsaved')
    return stored
  }, [response])
  // Resolves, when sent at once, to whether the backend stored it.
  const save = useCallback(
    (change: Answers, after = 0) => {
      changes.current += 1
      waiting.current = { ...waiting.current, ...here(), ...change }
      setCue('saving')
      window.clearTimeout(timer.current)
      if (!after) return flush()
      timer.current = window.setTimeout(flush, after)
      return Promise.resolve(false)
    },
    [flush],
  )
  useEffect(() => {
    const leave = () => {
      if (document.hidden) flush()
    }
    document.addEventListener('visibilitychange', leave)
    return () => {
      document.removeEventListener('visibilitychange', leave)
      flush()
    }
  }, [flush])
  const forget = useCallback(() => setCue('none'), [])
  return { cue, save, forget }
}
