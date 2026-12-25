import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { completion, fetchNames, loadNames, type NameIndex } from './names.ts'
import { PROMPT_MS, REST, REST_MS, ROTATION } from './prompts.ts'

// Firefox keeps a page that is left in memory, for Back. As it puts the page
// away it says that the page is out of view and then that the box has lost the
// focus, and it drops the messages sent meanwhile. React waits for one after a
// change of state, so a change made then leaves a page that draws nothing more
// once it is back. Hence the timer in useVisible, which runs when the page is
// back, and the check in onBlur.

// Whether the page's tab is in view, and how many times it has come back into
// view.
function useVisible() {
  const [visible, setVisible] = useState(!document.hidden)
  const [returns, setReturns] = useState(0)
  useEffect(() => {
    const update = () => {
      setVisible(!document.hidden)
      if (!document.hidden) setReturns((n) => n + 1)
    }
    const later = () => setTimeout(update)
    document.addEventListener('visibilitychange', later)
    return () => document.removeEventListener('visibilitychange', later)
  }, [])
  return { visible, returns }
}

// The search box's rotating example queries, as an index into ROTATION. With
// once, they stop on REST after one pass instead of looping. They pause while
// the tab is out of view or the prompt is not shown, so a visitor who opens
// the page in the background still sees the first prompts first. The CSS
// animation keeps running while the tab is hidden and ends faded out, so on
// each return the key changes to remount the prompt, and resumed swaps in an
// animation that holds it in full view for the restarted timer before fading
// it out, rather than fading in a prompt already read.
function usePrompt({ once = false, shown = true } = {}) {
  const { visible, returns } = useVisible()
  const [{ prompt, since }, setPrompt] = useState({ prompt: 0, since: returns })
  const held = once && ROTATION[prompt] === REST
  useEffect(() => {
    if (held || !visible || !shown) return
    const timer = setTimeout(
      () => setPrompt({ prompt: (prompt + 1) % ROTATION.length, since: returns }),
      ROTATION[prompt] === REST ? REST_MS : PROMPT_MS,
    )
    return () => clearTimeout(timer)
  }, [prompt, held, visible, shown, returns])
  const resumed = returns !== since ? ' resumed' : ''
  return {
    prompt,
    key: held ? `${prompt}` : `${prompt}.${returns}`,
    className: held ? 'prompt held' : ROTATION[prompt] === REST ? `prompt rest${resumed}` : `prompt${resumed}`,
  }
}

// How the search box filled in a query rather than it being typed: a name
// completed, or the example query it showed taken.
type Filled = 'complete' | 'example'

// How long the names give way to first results that don't come.
const WAIT_MS = 10_000

// The search box, with the rotating example queries while it is empty. With
// once, they stop after one pass, as usePrompt's once does. Tab or the right
// arrow in the empty box takes the example on show and searches it, as they
// complete a name; the resting prompt is no query and is not taken. waiting
// is whether the page's first results are still to come, which the names give
// way to.
export function SearchBox({
  value,
  onChange,
  loading = false,
  autoFocus = false,
  once = false,
  waiting = false,
}: {
  value: string
  onChange: (value: string, filled?: Filled) => void
  loading?: boolean
  autoFocus?: boolean
  once?: boolean
  waiting?: boolean
}) {
  const { prompt, key, className } = usePrompt({ once, shown: !value })
  const input = useRef<HTMLInputElement>(null)
  const [names, setNames] = useState<NameIndex | null>(null)
  const [focused, setFocused] = useState(false)
  // Whether the caret is at the end of the query with nothing selected.
  const [atEnd, setAtEnd] = useState(true)
  const [composing, setComposing] = useState(false)
  // A query whose completion Escape dismissed, until it changes.
  const [dismissed, setDismissed] = useState<string | null>(null)
  // Whether the query is wider than the box, which scrolls it out of line
  // with the completion.
  const [overflow, setOverflow] = useState(false)
  useLayoutEffect(() => {
    const el = input.current
    setOverflow(!!el && el.scrollWidth > el.clientWidth)
  }, [value])

  const focus = () => {
    setFocused(true)
    fetchNames()
  }
  // autoFocus focuses the box before its handlers may run.
  useEffect(() => {
    if (document.activeElement === input.current) focus()
  }, [])
  // Prepares the names once the page has painted what it has to show.
  useEffect(() => {
    if (!focused) return
    let timer: ReturnType<typeof setTimeout>
    const load = () => loadNames().then(setNames)
    const frame = requestAnimationFrame(() => {
      timer = setTimeout(load, waiting ? WAIT_MS : 0)
    })
    return () => {
      cancelAnimationFrame(frame)
      clearTimeout(timer)
    }
  }, [focused, waiting])
  const caret = (el: HTMLInputElement) => setAtEnd(el.selectionStart === el.value.length && el.selectionEnd === el.value.length)

  const ghost =
    names && focused && atEnd && !composing && !overflow && value !== dismissed ? completion(value, names) : null
  const example = !value && ROTATION[prompt] !== REST ? ROTATION[prompt] : null
  const fill = (text: string, how: Filled) => {
    onChange(text, how)
    requestAnimationFrame(() => {
      const el = input.current
      if (!el) return
      el.setSelectionRange(el.value.length, el.value.length)
      el.scrollLeft = el.scrollWidth
    })
  }

  return (
    <div className={loading ? 'searchbox loading' : 'searchbox'}>
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="10.5" cy="10.5" r="6.5" />
        <path d="M15.5 15.5L20 20" />
      </svg>
      <div className="field">
        <input
          ref={input}
          type="search"
          value={value}
          onChange={(e) => {
            caret(e.target)
            onChange(e.target.value)
          }}
          onSelect={(e) => caret(e.currentTarget)}
          onFocus={focus}
          onBlur={() => {
            if (!document.hidden) setFocused(false)
          }}
          onCompositionStart={() => setComposing(true)}
          onCompositionEnd={() => setComposing(false)}
          onKeyDown={(e) => {
            if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || composing) return
            if (e.key === 'Tab' || e.key === 'ArrowRight') {
              if (!ghost && !example) return
              e.preventDefault()
              if (ghost) fill(value + ghost.rest, 'complete')
              else fill(example!, 'example')
            } else if (ghost && e.key === 'Escape') {
              e.preventDefault()
              setDismissed(value)
            }
          }}
          aria-label="Search projects"
          autoFocus={autoFocus}
        />
        {/* The rest of a name being typed, after an invisible copy of what is
            typed so that it starts where the typing ends. A tap on it
            completes the name, for keyboards without Tab. */}
        {ghost && (
          <span className="ghost" aria-hidden="true">
            <span className="typed">{value}</span>
            <span
              className="rest"
              onPointerDown={(e) => {
                e.preventDefault()
                fill(value + ghost.rest, 'complete')
              }}
            >
              {ghost.rest}
            </span>
          </span>
        )}
        <span className="announce" aria-live="polite">
          {ghost ? `${ghost.name}: press Tab to complete` : ''}
        </span>
        {!value && (
          <span key={key} className={className} aria-hidden="true">
            {ROTATION[prompt]}
          </span>
        )}
      </div>
      {value && (
        <button
          className="clear"
          onClick={() => {
            onChange('')
            input.current?.focus()
          }}
          aria-label="Clear search"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        </button>
      )}
    </div>
  )
}
