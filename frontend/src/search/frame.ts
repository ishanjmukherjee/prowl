import { type SearchResponse } from '../api/types.ts'
import { FIRST_YEAR, LAST_YEAR, SOURCES } from '../project.ts'
import { type Query } from './query.ts'

// The search page's frame: the page as the app first draws it, before any
// answer. The server sends it in the HTML, so that a visitor sees the page
// and can type before the app has come, and the app then takes it over as it
// stands (see main.tsx). Where the address asks for every project, the frame
// holds the newest of them too, which are the same for every visitor.

// Shows the frame with the query in the address. draw.tsx writes this and
// watchScript into the HTML as text, so they can use nothing from outside
// themselves. The page with a query and the one without differ only between
// start and rest, and the results go in before end. They are drawn from
// newest, which the app is left to draw them from until its answer comes. An
// address that shows more than its query, a filter or the notice that the
// query is too long, is left to the app.
export function showFrame(
  start: string,
  empty: string,
  asked: string,
  rest: string,
  results: string,
  end: string,
  filters: string[],
  longest: number,
  newest: SearchResponse,
) {
  const params = new URLSearchParams(window.location.search)
  const q = params.get('q') ?? ''
  if (filters.some((name) => params.has(name)) || q.trim().length > longest) return
  const root = document.getElementById('root')!
  const every = !q && !params.has('page')
  root.innerHTML = start + (q ? asked : empty) + rest + (every ? results : '') + end
  if (every) window.newest = newest
  const box = root.querySelector('input')!
  // Filled and focused as the app does it, which leaves the caret at the end.
  box.value = q
  box.focus()
  window.framed = window.location.href
  // The box and the years work by themselves. The app presses again what
  // else is pressed.
  window.onclick = (e) => {
    const button = (e.target as Element).closest<HTMLButtonElement>('#root button')
    window.pressed = null
    if (button?.matches('.sources *')) button.setAttribute('aria-pressed', String(button.classList.toggle('on')))
    else if (button?.matches('.clear')) {
      box.value = ''
      box.focus()
    } else window.pressed = button
  }
}

// Says so if the app's script can't be had (stopped) or fails as it starts
// (broken), in the words of TroubleNotice, which needs the app. A script that
// is only slow is waited for. Try again, and Enter in the box, then load the
// address of what the visitor left on the frame: sources are what its chips
// stand for, and years those that filter nothing. A page left to the app shows
// the notice alone, and tries its own address again.
export function watchScript(stopped: string, broken: string, sources: string[], years: string[]) {
  const script = document.querySelector<HTMLScriptElement>('script[src]')!
  const box = document.querySelector<HTMLInputElement>('.searchbox input')
  const again = () => {
    const left = new URLSearchParams(window.location.search)
    const edit = (name: string, value: string, ...ended: string[]) => {
      for (const n of ['page', ...ended]) left.delete(n)
      left.append(name, value)
    }
    if (box && box.value !== (left.get('q') ?? '')) edit('q', box.value, 'q', 'all', 'verbatim')
    document.querySelectorAll('.sources button').forEach((chip, i) => chip.matches('.on') && edit('source', sources[i]))
    document
      .querySelectorAll<HTMLSelectElement>('.years select')
      .forEach(({ value }, i) => value !== years[i] && edit(i ? 'to' : 'from', value))
    window.location.href = `?${left}`
  }
  const say = (notice: string) => {
    const region = document.querySelector('main [role=status]')
    const place = region ?? document.getElementById('root')!
    // It takes the place of the count, where there is one.
    document.querySelector('main .tally')?.remove()
    place.className = region ? 'tally' : 'page'
    place.innerHTML = notice
    const button = place.querySelector('button')
    if (button) button.onclick = again
    box?.addEventListener('keydown', (e) => e.key === 'Enter' && !e.isComposing && again())
  }
  script.onerror = () => say(stopped)
  window.onerror = (_, source) => source === script.src && say(broken)
}

// What the visitor changed on the frame drawn for a query: the query, and the
// filters, of which it showed none.
export function leftOnFrame(shown: string) {
  const [q, from, to] = Array.from(
    document.querySelectorAll<HTMLInputElement | HTMLSelectElement>('.searchbox input, .years select'),
    (el) => el.value,
  )
  const chips = document.querySelectorAll('.sources button')
  const sources = SOURCES.map(([s]) => s).filter((_, i) => chips[i].matches('.on'))
  const left: Partial<Query> = {}
  // The box leaves out the line breaks an address can hold.
  if (q !== shown.replace(/[\r\n]/g, '')) left.q = q
  if (sources.length) left.sources = sources
  if (from !== String(FIRST_YEAR)) left.from = from
  if (to !== String(LAST_YEAR)) left.to = to
  return left
}
