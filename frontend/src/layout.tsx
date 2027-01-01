import wordmark from './wordmark.json'
import { Feedback } from './feedback/Feedback.tsx'
import { FIRST_YEAR } from './project.ts'
import { PROJECTS } from './size.ts'
import { indexSize } from './text.ts'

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

export function Header({ lede }: { lede?: boolean }) {
  return (
    <header>
      <h1>
        <a href="/">
          <Wordmark />
        </a>
      </h1>
      <Feedback>
        {lede && (
          <p className="lede">
            {PROJECTS >= 100 && `${indexSize(PROJECTS)} `}
            Northwestern undergraduate research projects since {FIRST_YEAR}:{' '}
            <a href="https://undergradresearch.northwestern.edu/funding/surg/">SURG</a> and academic-year grants,{' '}
            <a href="https://undergradresearch.northwestern.edu/share/expo/">Expo</a> projects, honors theses,{' '}
            <a href="https://thenurj.com/">NURJ</a> papers, and{' '}
            <a href="https://historicalstudies.northwestern.edu/fellowships/leopold-fellows/">Leopold</a> fellowships. Search
            by topic, method, field, or person.
          </p>
        )}
      </Feedback>
    </header>
  )
}
