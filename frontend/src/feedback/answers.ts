import { randomId, recall } from '../storage.ts'
import { clientInfo, internal, onScreen, visit } from '../telemetry.ts'

// The feedback form's answers, as the backend's feedback names them and as
// the form words them.
export const FOUND = [
  ['yes', 'Yes'],
  ['partly', 'Partly'],
  ['no', 'No'],
  ['browsing', 'Just looking around'],
] as const
export type Found = (typeof FOUND)[number][0]
export const ROLES = [
  ['undergraduate', 'Undergraduate'],
  ['graduate', 'Graduate student'],
  ['faculty_staff', 'Faculty or staff'],
  ['alum', 'Alum'],
  ['other', 'Someone else'],
] as const
type Role = (typeof ROLES)[number][0]
// What the text box asks, which follows from whether the visitor found what
// they were looking for: what they did or wanted, never what they might do.
// A hint adds what the question leaves out: a second thing worth telling,
// or what the visitor could not know.
const SEARCH_SENT = 'Your search is sent along, so describe what you wanted in your own words.'
export const FOLLOW_UP: Record<Found | 'unasked', { label: string; hint?: string }> = {
  yes: { label: 'What did you come here to find?', hint: 'And anything that was harder than it should have been.' },
  partly: { label: 'What were you hoping to find?', hint: SEARCH_SENT },
  no: { label: 'What were you hoping to find?', hint: SEARCH_SENT },
  browsing: { label: 'What was unclear or surprising?' },
  unasked: { label: 'What would you like us to know?' },
}
// The most characters of text and of email the backend keeps.
export const MAX_FEEDBACK = 20000
export const MAX_EMAIL = 1000
// The field no visitor sees, which a script that fills every field fills.
export const TRAP = 'topic'

// A response to the feedback form while it is being written: its id, by
// which the backend makes one row of the parts it is sent in, and its
// answers. It is kept for the tab until it is sent, so closing the form or
// reloading the page loses nothing.
export type Draft = { response: string; found: Found | null; role: Role | null; text: string; email: string }

export function readDraft(): Draft {
  try {
    const d = JSON.parse(recall('feedback') || 'null')
    if (typeof d?.response === 'string')
      return {
        response: d.response,
        found: FOUND.some(([v]) => v === d.found) ? d.found : null,
        role: ROLES.some(([v]) => v === d.role) ? d.role : null,
        text: typeof d.text === 'string' ? d.text : '',
        email: typeof d.email === 'string' ? d.email : '',
      }
  } catch {
    // Start a new one.
  }
  return { response: randomId(), found: null, role: null, text: '', email: '' }
}

// The parts of responses are sent one at a time, in the order given, so that
// an answer sent earlier never arrives after one that replaces it.
let feedbackSent: Promise<unknown> = Promise.resolve()

// What a part of a response holds: any of the answers, and the trap field.
export type Answers = Partial<Omit<Draft, 'response'>> & { [TRAP]?: string }

// Where the visitor is as they answer.
export const here = () => ({ path: window.location.pathname, search: window.location.search, seq: onScreen.seq })

// Sends a part of a response: the answers given, with where they were given.
// Resolves to whether the backend stored it.
export function sendFeedback(response: string, answers: Answers & Partial<ReturnType<typeof here>>) {
  const body = JSON.stringify({ response, visit: visit(), internal, ...answers })
  const sent = feedbackSent.then(async () => {
    try {
      // keepalive lets a tapped answer still arrive when the page is left.
      const resp = await fetch('/api/feedback', { method: 'POST', body, keepalive: true, headers: { 'X-Client': clientInfo } })
      return resp.ok
    } catch {
      return false
    }
  })
  feedbackSent = sent
  return sent
}

// Opens the feedback form from elsewhere on the page, with an answer to
// whether the visitor found what they were looking for chosen if they have
// chosen none: Feedback sets it while it is on the page.
export const feedbackForm: { open: (found?: Found) => void } = { open: () => {} }
