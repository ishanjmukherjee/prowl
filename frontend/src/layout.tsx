import wordmark from './wordmark.json'
import { Feedback } from './feedback/Feedback.tsx'

export const SITE = 'Prowl'

// The site's name as drawn letters, not type: design/wordmark/draw.py draws
// them and writes the outline. It takes the text colour, and its name is the
// heading's and the link's.
function Wordmark() {
  return (
    <svg className="wordmark" viewBox={`0 0 ${wordmark.width} ${wordmark.height}`} role="img" aria-label={SITE}>
      <path d={wordmark.path} fillRule="evenodd" />
    </svg>
  )
}

// Who built the site, under a rule at the foot of every page, for those who
// want to find out more or have something to say about it.
export function Footer() {
  return (
    <footer className="credit">
      Built by{' '}
      <a href="https://ishanjmukherjee.github.io/" target="_blank" rel="noopener">
        Ishan Mukherjee
      </a>
    </footer>
  )
}

// feedback: whether the way to give it is here, rather than elsewhere on the page.
export function Header({ feedback = true }: { feedback?: boolean }) {
  return (
    <header>
      <h1>
        <a href="/">
          <Wordmark />
        </a>
      </h1>
      {feedback && <Feedback />}
    </header>
  )
}
