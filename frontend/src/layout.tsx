import wordmark from './wordmark.json'
import { Feedback } from './feedback/Feedback.tsx'
import { FIRST_YEAR } from './project.ts'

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

// What the site is, in a line: under the wordmark, or over the filters beside
// the results.
export function Tagline() {
  return <p className="tagline">Northwestern undergraduate research since {FIRST_YEAR}</p>
}

// feedback: whether the way to give it is here, rather than elsewhere on the page.
export function Header({ tagline = false, feedback = true }: { tagline?: boolean; feedback?: boolean }) {
  return (
    <header>
      <h1>
        <a href="/">
          <Wordmark />
        </a>
      </h1>
      {feedback && <Feedback>{tagline && <Tagline />}</Feedback>}
    </header>
  )
}
