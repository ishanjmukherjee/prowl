import { useEffect, useId, useRef } from 'react'
import { reportAsk } from '../telemetry.ts'
import { FOLLOW_UP, FOUND, type Found, MAX_FEEDBACK } from './answers.ts'
import { type Asking, noteAsked } from './asking.ts'
import { Question, Saved } from './controls.tsx'
import { SAVE_AFTER_MS, useSaving } from './saving.ts'

// The feedback question among the results. One tap answers it, and the
// answer is sent then; the text box that follows is for whoever has more to
// say. The log is told when it comes into view and if it is closed
// unanswered, and the browser remembers both (see readAsked).
export function Ask({ asking, onChange }: { asking: Asking; onChange: (edit: Partial<Asking>) => void }) {
  const id = useId()
  const card = useRef<HTMLElement>(null)
  const { cause, response, found, text, seen, state } = asking
  const { cue, save } = useSaving(response)
  useEffect(() => {
    if (seen) return
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return
        observer.disconnect()
        onChange({ seen: true })
        reportAsk('ask', cause)
        noteAsked(false)
      },
      { threshold: 0.5 },
    )
    observer.observe(card.current!)
    return () => observer.disconnect()
  }, [cause, seen, onChange])

  function answer(value: Found | null) {
    if (!value) return
    onChange({ found: value, state: 'writing' })
    noteAsked(true)
    save({ found: value })
  }

  async function send(e: React.FormEvent) {
    e.preventDefault()
    if (state === 'sending') return
    onChange({ state: 'sending' })
    onChange({ state: (await save({ found, text })) ? 'sent' : 'failed' })
  }

  const ask = FOLLOW_UP[found ?? 'unasked']
  return (
    <aside ref={card} className="ask" aria-label="Feedback">
      <button
        className="close"
        aria-label="Close"
        onClick={() => {
          if (state === 'asking') reportAsk('dismiss', cause)
          noteAsked(false)
          onChange({ state: 'closed' })
        }}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M6 6l12 12M18 6L6 18" />
        </svg>
      </button>
      {state === 'asking' ? (
        <Question legend="Did you find what you were looking for?" options={FOUND} value={found} onChange={answer} />
      ) : state === 'sent' ? (
        <p className="thanks" role="status">
          Thank you. Your feedback has been sent.
        </p>
      ) : (
        <form onSubmit={send}>
          <div className="answer">
            <label htmlFor={`${id}-text`}>{ask.label}</label>
            {ask.hint && (
              <p id={`${id}-hint`} className="about">
                {ask.hint}
              </p>
            )}
            <textarea
              id={`${id}-text`}
              aria-describedby={ask.hint ? `${id}-hint` : undefined}
              rows={3}
              maxLength={MAX_FEEDBACK}
              value={text}
              onChange={(e) => {
                onChange({ text: e.target.value, state: state === 'sending' ? state : 'writing' })
                save({ text: e.target.value }, SAVE_AFTER_MS)
              }}
            />
          </div>
          <div className="actions">
            <button type="submit" className="send" aria-disabled={state === 'sending'}>
              {state === 'sending' ? 'Sending…' : 'Send'}
            </button>
            {state === 'failed' ? (
              <p className="note error" role="alert">
                Couldn’t send. What you wrote is still here. Try again in a moment.
              </p>
            ) : (
              <Saved cue={state === 'sending' ? 'none' : cue} />
            )}
          </div>
        </form>
      )}
    </aside>
  )
}
