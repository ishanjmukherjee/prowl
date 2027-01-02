import { type Source } from '../project.ts'
import { ExternalIcon } from '../result/Links.tsx'

// Each program in a sentence of its own page's, word for word, and that page.
// Honors theses have none: no page describes them as one program.
const PROGRAMS: Partial<Record<Source, { says: string; name: string; url: string }>> = {
  surg: {
    says: 'Summer URGs provide a $4,000 stipend to cover living expenses for eight weeks of full-time research on an independent academic or creative project, in all fields of study, under faculty supervision.',
    name: 'SURG',
    url: 'https://undergradresearch.northwestern.edu/funding/surg/',
  },
  ay_urg: {
    says: 'AYURGs provide up to $1,000 to pay for your research expenses to do an independent academic or creative project, in all fields of study, under faculty supervision.',
    name: 'Academic Year URG',
    url: 'https://undergradresearch.northwestern.edu/funding/ayurg/',
  },
  expo: {
    says: 'This yearly event celebrates the amazing accomplishments and discoveries of Northwestern undergraduates with poster presentations and curated student panel talks.',
    name: 'Expo',
    url: 'https://undergradresearch.northwestern.edu/share/expo/',
  },
  nurj: {
    says: 'As the only peer- and faculty-reviewed journal of undergraduate research at Northwestern University, NURJ serves to introduce undergraduates to the review and publication processes indicative of the research world.',
    name: 'NURJ',
    url: 'https://thenurj.com/',
  },
  leopold: {
    says: 'Leopold Fellows work on current faculty research projects, learning how to interpret complex archival and documentary materials.',
    name: 'Leopold',
    url: 'https://historicalstudies.northwestern.edu/fellowships/leopold-fellows/',
  },
}

// What the program is that the results are all from, over them, for whoever
// has not heard of it.
export function Program({ source }: { source: Source }) {
  const program = PROGRAMS[source]
  return (
    program && (
      <p className="program">
        {program.says}{' '}
        <a href={program.url} target="_blank" rel="noopener">
          About {program.name}
          <ExternalIcon />
        </a>
      </p>
    )
  )
}
