import { type Paper, type Thesis } from '../api/types.ts'
import { department, type Grant, SOURCE_NAMES } from '../project.ts'

// A link to one of a project's sources, as the query log knows it (link and
// record) and as the card words it.
export type SourceLink = { record: string; link: string; href: string; label: string; pdf: boolean }

// What a listing's hosted PDF is called on the card.
export const PDF_NAMES = { poster: 'poster', slides: 'slides', document: 'PDF' }

export function sourceLink(record: string, link: string, href: string, label: string, pdf = false): SourceLink {
  return { record, link, href, label, pdf }
}

// A grant's list of winners, which names many.
export const winnersLink = (g: Grant) => sourceLink(g.id, g.source, g.url, `${SOURCE_NAMES[g.source]} ${g.year} winners`)

// Where a NURJ paper's link goes, as its label says after "NURJ" and the
// year: its post on thenurj.com ("Q&A" where the post has a Q&A with the
// student, whether or not a paper is attached), Scribd, or the Wayback
// Machine's capture of the Issuu volume it was printed in.
export function paperLink(x: Paper) {
  const host = new URL(x.url).hostname
  if (host === 'web.archive.org') return 'on Issuu (archived)'
  if (host.endsWith('scribd.com')) return 'on Scribd'
  return x.qa ? 'Q&A' : 'post'
}

// The MMSS thesis library's front page, behind a Northwestern login.
const MMSS_LIBRARY = 'https://nuwildcat.sharepoint.com/sites/WNB-MMSS-Library/Thesis%20Library%20Public/'

// A thesis's source: its technical report, its department's list of honors
// theses, or the MMSS library. The library is linked at its front page, also
// for a thesis whose paper Prowl hosts (the library's copy of which is the
// same file), and says so where it has only the catalog entry.
export function thesisLink(t: Thesis): SourceLink {
  if (t.report) return sourceLink(t.id, t.source, t.url, 'Technical report', t.url.endsWith('.pdf'))
  if (department(t) === 'MMSS')
    return sourceLink(t.id, t.source, MMSS_LIBRARY, t.pdf ? 'MMSS thesis library' : 'MMSS thesis library (paper unavailable)')
  const [from, to] = t.academic_year.split('-')
  return sourceLink(t.id, t.source, t.url, `${t.department} honors theses, ${from}–${to.slice(2)}`, t.url.endsWith('.pdf'))
}
