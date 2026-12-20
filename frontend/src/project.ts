// A poster's listing: a poster presented by several students may be listed
// once per presenter.
type Listing = {
  id: string
  title: string | null // null when the program prints none (the 2003 Symposium)
  presenters: string[]
  advisors: string[]
  abstract: string
  url: string // the program PDF, opening at the abstract's page
  page: number | null
  // Where the abstract is from when the program printed none (Expo 2020's
  // one project never posted online has the student's abstract from elsewhere).
  abstract_source: { name: string; url: string } | null
  // The listing's poster, slides or other document from ForagerOne, hosted at
  // files.prowl.nu (Expo 2020's and 2022's).
  pdf: { url: string; kind: 'poster' | 'slides' | 'document' } | null
}
// One source's account of the project: a SURG or AY URG grant (with its
// students and advisors), an Expo or Symposium poster (with its listings), or
// an honors thesis or NURJ paper (with its students, advisors and abstract,
// which a thesis list may not give), or a Leopold fellowship on a faculty
// member's project (with its fellows as students and that faculty as advisors).
export type ProjectRecord = {
  id: string
  source: string
  kind: 'grant' | 'presentation' | 'thesis' | 'paper' | 'fellowship'
  year: number
  title: string | null
  url: string
  students?: string[]
  advisors?: string[]
  listings?: Listing[]
  abstract?: string | null
  department?: string
  academic_year?: string // a thesis's, fellowship's or AY URG grant's, as "2019-20"
  report?: string | null // a Computer Science thesis's technical report number
  // An AY URG grant's kind as its list names it ("Conference Travel Grant"),
  // and the venue or purpose the list gives, where it gives one.
  grant?: string
  note?: string | null
  pdf?: string | null // a NURJ paper's PDF or an MMSS thesis's paper, hosted at files.prowl.nu
  qa?: boolean // a NURJ paper whose url is a post with a Q&A with the student
  // A fellowship's project as its entry describes it, where it prints no
  // title or beside one; its abstract is what the faculty member wrote in
  // offering the project, and offered the document that is from.
  description?: string | null
  offered?: string | null
}
// title is null when none of the project's sources prints one; made_title is
// then a plain description of it written from its abstract, if it has one.
export type Project = {
  id: string
  share: number
  title: string | null
  made_title: string | null
  disciplines: string[] // the ids of those it is filed under, the main one first
  records: ProjectRecord[] // in the order the project went through them, earliest first
  named?: string[] // the names printed on it that the query names a person by
}
export type ExpoEntry = Listing & { year: number; source: string; record: string }

// The source filters, as the row of them reads.
export const SOURCES = [
  ['surg', 'Grants'],
  ['expo', 'Expo projects'],
  ['theses', 'Theses'],
  ['nurj', 'NURJ papers'],
  ['leopold', 'Leopold fellows'],
] as const
export type Source = (typeof SOURCES)[number][0]

// The years any record falls in: the oldest thesis is from 1980.
export const FIRST_YEAR = 1980
export const LAST_YEAR = 2026
// Newest first, as the year dropdowns list them.
export const YEARS = Array.from({ length: LAST_YEAR - FIRST_YEAR + 1 }, (_, i) => LAST_YEAR - i)
// What tags and links call each source.
export const SOURCE_NAMES: Record<string, string> = {
  surg: 'SURG',
  ay_urg: 'AY URG',
  expo: 'Expo',
  symposium: 'Symposium',
  theses: 'Thesis',
  nurj: 'NURJ',
  leopold: 'Leopold',
}
// A department as a thesis tag names it.
const DEPARTMENTS: Record<string, string> = {
  'Mathematical Methods in the Social Sciences': 'MMSS',
}
export const department = (r: ProjectRecord) => DEPARTMENTS[r.department!] ?? r.department!

// What a project whose sources print no title is called: on the result
// itself, as its heading; inside a project, a section says only "untitled".
const UNTITLED = 'Untitled Project'
// A project's name where it has no printed title: "Untitled Project", and
// what it is about when it has a made title.
export const untitled = (project: Project) => (project.made_title ? `${UNTITLED}: ${project.made_title}` : UNTITLED)

// A fellowship's or AY URG grant's academic year, as "2019–20".
export const academicYear = (r: ProjectRecord) => r.academic_year!.replace('-', '–')
