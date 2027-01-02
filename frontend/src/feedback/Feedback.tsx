import { useEffect, useId, useRef, useState } from 'react'
import { keep } from '../storage.ts'
import { type Draft, feedbackForm, FOLLOW_UP, FOUND, type Found, MAX_EMAIL, MAX_FEEDBACK, readDraft, ROLES, TRAP } from './answers.ts'
import { noteAsked } from './asking.ts'
import { Question, Saved } from './controls.tsx'
import { SAVE_AFTER_MS, useSaving } from './saving.ts'

// The way to give feedback: a button, in the header or where the stylesheet
// puts it, and the form it opens. Every answer is optional, and each is sent as it is given (see
// useSaving), so a form left at any point still counts; Send sends
// everything and ends the response.
//
// On a phone the form opens in the page, under the header (whose tagline is
// passed as children, to come before it), since over the page it would
// hide the results it is about; elsewhere it opens as a dialog.
export function Feedback({ children }: { children?: React.ReactNode }) {
  const id = useId()
  const opener = useRef<HTMLButtonElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const title = useRef<HTMLHeadingElement>(null)
  // Whether a press began on the backdrop: a drag that selects text may end
  // there, and should not close the form.
  const pressedOutside = useRef(false)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [trap, setTrap] = useState('')
  const [state, setState] = useState<'writing' | 'empty' | 'sending' | 'failed' | 'sent'>('writing')
  // Where the form is open: in the page, in the dialog, or nowhere.
  const [shown, setShown] = useState<'page' | 'dialog' | null>(null)
  const { cue, save, forget } = useSaving(draft?.response)

  function open(found?: Found) {
    let opened = draft
    if (!opened || state === 'sent') {
      opened = readDraft()
      setState('writing')
      forget()
    }
    // Chosen for the visitor, to change or take back; sent only on Send.
    if (found && !opened.found) {
      opened = { ...opened, found }
      keep('feedback', JSON.stringify(opened))
    }
    setDraft(opened)
    setShown(window.matchMedia('(max-width: 560px)').matches ? 'page' : 'dialog')
  }
  useEffect(() => {
    feedbackForm.open = open
  })
  // The dialog returns focus to the button itself when it closes.
  function close() {
    if (shown === 'page') opener.current!.focus()
    setShown(null)
  }
  useEffect(() => {
    if (shown === 'dialog' && !dialog.current!.open) dialog.current!.showModal()
    if (shown === 'page') {
      title.current!.scrollIntoView({ block: 'nearest' })
      title.current!.focus({ preventScroll: true })
    }
    if (shown === null && dialog.current!.open) dialog.current!.close()
  }, [shown])
  // In the page, the thanks take the place of a form many times as tall,
  // which was scrolled to its end: bring them into view.
  useEffect(() => {
    if (state !== 'sent' || shown !== 'page') return
    title.current!.scrollIntoView({ block: 'center' })
    title.current!.focus({ preventScroll: true })
  }, [state, shown])

  // An answer given: kept for the tab, and sent, a tapped one at once and a
  // typed one after a moment.
  function edit(change: Partial<Omit<Draft, 'response'>>, after = 0) {
    const next = { ...draft!, ...change }
    setDraft(next)
    keep('feedback', JSON.stringify(next))
    if (state !== 'sending') setState('writing')
    save(change, after)
  }

  async function send(e: React.FormEvent) {
    e.preventDefault()
    if (state === 'sending') return
    const { response: _, ...answers } = draft!
    if (!answers.found && !answers.role && !answers.text.trim() && !answers.email.trim()) {
      setState('empty')
      return
    }
    setState('sending')
    if (await save({ ...answers, [TRAP]: trap })) {
      keep('feedback', '')
      noteAsked(true)
      setState('sent')
    } else setState('failed')
  }

  const ask = FOLLOW_UP[draft?.found ?? 'unasked']
  const form = (
    <div className="sheet">
      <button className="close" aria-label="Close" onClick={close}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M6 6l12 12M18 6L6 18" />
        </svg>
      </button>
      {state === 'sent' ? (
        <>
          <h2 ref={title} id={`${id}-title`} tabIndex={-1}>
            Thank you
          </h2>
          <p className="intro" role="status">
            Your feedback has been sent.
          </p>
          <button className="send" onClick={close}>
            Back to Prowl
          </button>
        </>
      ) : (
        draft && (
          <>
            <h2 ref={title} id={`${id}-title`} tabIndex={-1}>
              Feedback on Prowl
            </h2>
            <p className="intro">Answer as much or as little as you like.</p>
            <form onSubmit={send}>
              <Question
                legend="Did you find what you were looking for?"
                options={FOUND}
                value={draft.found}
                onChange={(found) => edit({ found })}
              />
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
                  rows={4}
                  maxLength={MAX_FEEDBACK}
                  value={draft.text}
                  onChange={(e) => edit({ text: e.target.value }, SAVE_AFTER_MS)}
                />
              </div>
              <Question legend="Which describes you?" options={ROLES} value={draft.role} onChange={(role) => edit({ role })} />
              <div className="answer">
                <label htmlFor={`${id}-email`}>Email, if you would like a reply</label>
                {/* Not type="email", which refuses to send what is not
                    an address: whatever is typed here is worth having. */}
                <input
                  id={`${id}-email`}
                  type="text"
                  inputMode="email"
                  autoComplete="email"
                  autoCapitalize="off"
                  spellCheck={false}
                  maxLength={MAX_EMAIL}
                  value={draft.email}
                  onChange={(e) => edit({ email: e.target.value }, SAVE_AFTER_MS)}
                />
              </div>
              <div className="trap" aria-hidden="true">
                <label>
                  Leave this empty
                  <input name={TRAP} tabIndex={-1} autoComplete="off" value={trap} onChange={(e) => setTrap(e.target.value)} />
                </label>
              </div>
              <div className="actions">
                <button type="submit" className="send" aria-disabled={state === 'sending'}>
                  {state === 'sending' ? 'Sending…' : 'Send'}
                </button>
                {state === 'failed' ? (
                  <p className="note error" role="alert">
                    Couldn’t send. What you wrote is still here. Try again in a moment.
                  </p>
                ) : state === 'empty' ? (
                  <p className="note" role="status">
                    There’s nothing to send yet.
                  </p>
                ) : (
                  <Saved cue={state === 'sending' ? 'none' : cue} />
                )}
              </div>
            </form>
          </>
        )
      )}
    </div>
  )
  return (
    <>
      <button ref={opener} className="feedback-open" aria-expanded={shown === 'page' ? true : undefined} onClick={() => (shown ? close() : open())}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M5 5h14a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1h-7l-4.5 3.5V17H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Z" />
        </svg>
        Feedback
      </button>
      {children}
      {shown === 'page' && (
        <section className="feedback in-page" aria-labelledby={`${id}-title`}>
          {form}
        </section>
      )}
      <dialog
        ref={dialog}
        className="feedback"
        aria-labelledby={`${id}-title`}
        onClose={() => setShown(null)}
        onPointerDown={(e) => {
          pressedOutside.current = e.target === dialog.current
        }}
        onClick={(e) => {
          if (e.target === dialog.current && pressedOutside.current) close()
        }}
      >
        {/* The sheet fills the dialog, so that only the backdrop is the dialog itself. */}
        {shown === 'dialog' && form}
      </dialog>
    </>
  )
}
