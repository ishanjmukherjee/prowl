import { type Source } from '../project.ts'
import { ExternalIcon } from '../result/Links.tsx'

// What each program is, and its page. Each fits three lines on a phone.
const PROGRAMS: Record<Source, { says: string; name?: string; url?: string }> = {
  surg: {
    says: 'Summer Undergraduate Research Grants (SURGs) pay students to spend eight weeks on a research project of their own.',
    name: 'SURG',
    url: 'https://undergradresearch.northwestern.edu/funding/surg/',
  },
  ay_urg: {
    says: 'Academic Year Undergraduate Research Grants (AY URGs) cover the costs of research that students do during the school year.',
    name: 'AY URG',
    url: 'https://undergradresearch.northwestern.edu/funding/ayurg/',
  },
  expo: {
    says: 'The Undergraduate Research & Arts Expo is a yearly event where students present their work in posters and talks.',
    name: 'the Expo',
    url: 'https://undergradresearch.northwestern.edu/share/expo/',
  },
  // Many departments' programs, with no one page.
  theses: {
    says: 'Students write these for honors in their department, or for Mathematical Methods in the Social Sciences (MMSS).',
  },
  nurj: {
    says: 'The Northwestern Undergraduate Research Journal (NURJ) publishes student research reviewed by peers and faculty.',
    name: 'NURJ',
    url: 'https://thenurj.com/',
  },
  leopold: {
    says: 'Leopold Fellows are undergraduates paid to help professors with their historical research.',
    name: 'Leopold',
    url: 'https://historicalstudies.northwestern.edu/fellowships/leopold-fellows/',
  },
}

// What the program is that the results are all from, over them, for whoever
// has not heard of it.
export function Program({ source }: { source: Source }) {
  const { says, name, url } = PROGRAMS[source]
  return (
    <p className="program">
      {says}
      {url && (
        <>
          {' '}
          <a href={url} target="_blank" rel="noopener">
            About {name}
            <ExternalIcon />
          </a>
        </>
      )}
    </p>
  )
}
