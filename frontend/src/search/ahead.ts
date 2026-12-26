import { type PointerEvent } from 'react'
import { send } from '../api/request.ts'
import type { SearchResponse } from '../api/types.ts'
import { apiUrl, type Query } from './query.ts'

// Searches asked for just before the visitor asks for them, so that the answer
// is there, or on its way, when they do: the next page of results as they near
// the end of the one before, and the search a control leads to as a mouse rests
// on it or it is pressed. As they may not go on to it, the query log leaves
// these requests out, going by their cause, and the search is still sent once
// they do. Each has one try, about which nothing is said, and none is made for
// a visitor whose browser is set to save data.
type Ahead = {
  turn: AbortController
  // Its answer, or null where none comes that has results to show.
  answer: Promise<SearchResponse | null>
  over: boolean
}
// Those asked for since the last search, by URL. Only one is on its way at a
// time: another ends it, and leaves those whose answers have come.
const asked = new Map<string, Ahead>()

export function askAhead(query: Query) {
  const url = apiUrl(query)
  const { connection } = navigator as { connection?: { saveData?: boolean } }
  if (asked.has(url) || connection?.saveData) return
  for (const [other, { turn, over }] of asked) {
    if (over) continue
    turn.abort()
    asked.delete(other)
  }
  const { turn, answer } = send(url, { 'X-Cause': 'ahead' }, 'low')
  const read = async () => {
    const response: SearchResponse = await (await answer).json()
    return response.results.length ? response : null
  }
  const ahead: Ahead = { turn, answer: read().catch(() => null), over: false }
  ahead.answer.then(() => (ahead.over = true))
  asked.set(url, ahead)
}

// What was asked for ahead of this search, if anything was. The rest is ended,
// as the visitor has gone elsewhere.
export function takeAhead(query: Query) {
  const taken = asked.get(apiUrl(query))
  for (const ahead of asked.values()) if (ahead !== taken) ahead.turn.abort()
  asked.clear()
  return taken
}

// How long a mouse is on a control before that is taken for a sign. One on its
// way from the search box to a result is seldom on a chip for as long.
const REST_MS = 80

// The control the mouse is on, or that was pressed last, and the wait there.
let on: Element | null = null
let timer: ReturnType<typeof setTimeout> | undefined

// What a control is given to have ask called when it is about to be used: once
// a mouse has rested on it, and as it is pressed, some 80 ms before the click.
// The mouse must have moved there itself: a control also comes under one lying
// still, as the page scrolls or its results change, which WebKit tells of as a
// move of no distance.
export const whenAimedAt = (ask: () => void) => ({
  onPointerMove: (e: PointerEvent) => {
    if (e.currentTarget === on || e.pointerType !== 'mouse' || !(e.movementX || e.movementY)) return
    on = e.currentTarget
    clearTimeout(timer)
    timer = setTimeout(ask, REST_MS)
  },
  onPointerLeave: () => {
    on = null
    clearTimeout(timer)
  },
  onPointerDown: (e: PointerEvent) => {
    on = e.currentTarget
    clearTimeout(timer)
    if (e.button === 0) ask()
  },
})
