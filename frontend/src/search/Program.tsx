import { type Source } from '../project.ts'

// What each program is, in a sentence that begins with its name, and its page.
// Each fits three lines on a phone.
const PROGRAMS: Record<Source, { name: string; says: string; url: string }> = {
  surg: {
    name: 'Summer Undergraduate Research Grants',
    says: '(SURGs) pay students to spend eight weeks on a research project of their own.',
    url: 'https://undergradresearch.northwestern.edu/funding/surg/',
  },
  ay_urg: {
    name: 'Academic Year Undergraduate Research Grants',
    says: '(AY URGs) cover the costs of research that students do during the school year.',
    url: 'https://undergradresearch.northwestern.edu/funding/ayurg/',
  },
  expo: {
    name: 'The Undergraduate Research & Arts Expo',
    says: 'is a yearly event where students present their work in posters and talks.',
    url: 'https://undergradresearch.northwestern.edu/share/expo/',
  },
  // Each department has its own rules. This says what most of them share.
  theses: {
    name: 'Honors theses',
    says: 'are long papers on original research that students write in their senior year, often to graduate with honors in their major.',
    url: 'https://weinberg.northwestern.edu/undergraduate/enrichment-opportunities/honors-awards/college-honors.html#department',
  },
  nurj: {
    name: 'The Northwestern Undergraduate Research Journal',
    says: '(NURJ) publishes student research reviewed by peers and faculty.',
    url: 'https://thenurj.com/',
  },
  leopold: {
    name: 'Leopold Fellows',
    says: 'are undergraduates paid to help professors with their historical research.',
    url: 'https://historicalstudies.northwestern.edu/fellowships/leopold-fellows/',
  },
}

// What the program is that the results are all from, over them, for whoever
// has not heard of it.
export function Program({ source }: { source: Source }) {
  const { name, says, url } = PROGRAMS[source]
  return (
    <p className="program">
      <a href={url} target="_blank" rel="noopener">
        {name}
      </a>{' '}
      {says}
    </p>
  )
}
