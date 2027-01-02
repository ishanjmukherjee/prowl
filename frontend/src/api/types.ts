// Written by npm run types from schema.json, which backend/responses.py
// writes. Change the models there, not this file.

export type ApiResponse = SearchResponse | ProjectResponse
/**
 * One source's account of a project.
 */
export type ProjectRecord = SurgGrant | AyUrgGrant | Presentation | Thesis | Paper | Fellowship

export interface SearchResponse {
  results: SearchResult[]
  /**
   * How many projects match, at every offset.
   */
  total: number
  /**
   * How many more the query ranks that are unlikely to be relevant, the
   * weaker matches; with all=1 they follow the matches and count in total
   * too.
   */
  weaker: number
  /**
   * The disciplines to offer, likeliest first.
   */
  disciplines: string[]
  counts: Counts
  filed: Filed | null
  read: Reading[]
}
export interface SearchResult {
  id: string
  /**
   * The number its link carries, prowl.nu/p/<share>.
   */
  share: number
  /**
   * The title its latest poster, thesis or paper prints, or for a project
   * of grants alone its latest grant's; null where no source prints one.
   */
  title: string | null
  /**
   * A plain title written from its abstract where no source prints one,
   * always shown as such ("Untitled Project: <made_title>").
   */
  made_title: string | null
  /**
   * The ids of those it is filed under, the main one first.
   */
  disciplines: string[]
  /**
   * In the order the project went through them, earliest first.
   */
  records: ProjectRecord[]
  /**
   * The names printed on it that the query names a person by.
   */
  named: string[]
}
/**
 * A SURG grant.
 */
export interface SurgGrant {
  id: string
  /**
   * The year of the grant, presentation or publication, or a thesis's
   * graduating year.
   */
  year: number
  /**
   * As the source prints it; null where it prints none.
   */
  title: string | null
  /**
   * Where a visitor can check the record: the winners page, program,
   * thesis page or PDF, or the paper's post.
   */
  url: string
  source: 'surg'
  kind: 'grant'
  students: string[]
  advisors: string[]
}
/**
 * An academic-year grant: an Academic Year URG, a conference travel
 * grant or a language grant.
 */
export interface AyUrgGrant {
  id: string
  /**
   * The year of the grant, presentation or publication, or a thesis's
   * graduating year.
   */
  year: number
  /**
   * As the source prints it; null where it prints none.
   */
  title: string | null
  /**
   * Where a visitor can check the record: the winners page, program,
   * thesis page or PDF, or the paper's post.
   */
  url: string
  source: 'ay_urg'
  kind: 'grant'
  /**
   * The grant's kind as its list names it ("Conference Travel Grant").
   */
  grant: string
  /**
   * As "2019-20".
   */
  academic_year: string
  /**
   * The venue or purpose the list gives, if it gives one.
   */
  note: string | null
  students: string[]
  advisors: string[]
}
/**
 * A poster at Expo or the Symposium, with its listings.
 */
export interface Presentation {
  id: string
  /**
   * The year of the grant, presentation or publication, or a thesis's
   * graduating year.
   */
  year: number
  /**
   * As the source prints it; null where it prints none.
   */
  title: string | null
  /**
   * Where a visitor can check the record: the winners page, program,
   * thesis page or PDF, or the paper's post.
   */
  url: string
  source: 'expo' | 'symposium'
  kind: 'presentation'
  listings: Listing[]
}
/**
 * A poster's listing in its program. A poster presented by several
 * students may be listed once per presenter.
 */
export interface Listing {
  id: string
  /**
   * null when the program prints none (the 2003 Symposium).
   */
  title: string | null
  /**
   * A project's people have one name each in all its records, also where
   * these print it several ways, so that a card shows one person once.
   */
  presenters: string[]
  advisors: string[]
  abstract: string
  /**
   * The program's PDF, opening at the listing's page.
   */
  url: string
  page: number | null
  abstract_source: AbstractSource | null
  pdf: ListingPdf | null
}
/**
 * Where a listing's abstract is from, when the program printed none
 * (Expo 2020's one project never posted online has the student's abstract
 * from elsewhere).
 */
export interface AbstractSource {
  name: string
  url: string
}
/**
 * A listing's poster, slides or other document from ForagerOne, which
 * Prowl hosts at files.prowl.nu (Expo 2020's and 2022's).
 */
export interface ListingPdf {
  url: string
  kind: 'poster' | 'slides' | 'document'
}
/**
 * An honors thesis, as one department's list gives it.
 */
export interface Thesis {
  id: string
  /**
   * The year of the grant, presentation or publication, or a thesis's
   * graduating year.
   */
  year: number
  /**
   * As the source prints it; null where it prints none.
   */
  title: string | null
  /**
   * Where a visitor can check the record: the winners page, program,
   * thesis page or PDF, or the paper's post.
   */
  url: string
  source: 'theses'
  kind: 'thesis'
  students: string[]
  advisors: string[]
  abstract: string | null
  department: string
  /**
   * As "2019-20".
   */
  academic_year: string
  /**
   * A Computer Science thesis's technical report number.
   */
  report: string | null
}
/**
 * A paper in the Northwestern Undergraduate Research Journal.
 */
export interface Paper {
  id: string
  /**
   * The year of the grant, presentation or publication, or a thesis's
   * graduating year.
   */
  year: number
  /**
   * As the source prints it; null where it prints none.
   */
  title: string | null
  /**
   * Where a visitor can check the record: the winners page, program,
   * thesis page or PDF, or the paper's post.
   */
  url: string
  source: 'nurj'
  kind: 'paper'
  students: string[]
  advisors: string[]
  abstract: string | null
  /**
   * The paper's PDF, which Prowl hosts at files.prowl.nu.
   */
  pdf: string | null
  /**
   * Whether url is a post with a Q&A with the student.
   */
  qa: boolean
}
/**
 * A year of Leopold Fellows assisting on one faculty member's project.
 */
export interface Fellowship {
  id: string
  /**
   * The year of the grant, presentation or publication, or a thesis's
   * graduating year.
   */
  year: number
  /**
   * As the source prints it; null where it prints none.
   */
  title: string | null
  /**
   * Where a visitor can check the record: the winners page, program,
   * thesis page or PDF, or the paper's post.
   */
  url: string
  source: 'leopold'
  kind: 'fellowship'
  /**
   * The fellows.
   */
  students: string[]
  /**
   * The faculty whose project it is.
   */
  advisors: string[]
  /**
   * As "2019-20".
   */
  academic_year: string
  /**
   * The project as the entry describes it, where it prints no title, or
   * beside one.
   */
  description: string | null
  /**
   * What the faculty member wrote in offering the project.
   */
  abstract: string | null
  /**
   * The document the abstract is from.
   */
  offered: string | null
}
/**
 * How many projects the search would match, weaker matches aside, with
 * each source filter, or each discipline, chosen in place of those that
 * are.
 */
export interface Counts {
  sources: {
    [k: string]: number
  }
  disciplines: {
    [k: string]: number
  }
}
/**
 * With two choices of discipline or more, the results come in two
 * parts: the projects filed under all of them, then the rest.
 */
export interface Filed {
  /**
   * How many choices there are.
   */
  of: number
  /**
   * How many projects are filed under all of them.
   */
  all: number
  /**
   * How many more are filed under some.
   */
  any: number
}
/**
 * A word of the query that no project uses, and the word the search
 * matched in its place, or would have, had it not been asked for every
 * word as typed.
 */
export interface Reading {
  typed: string
  as: string
}
export interface ProjectResponse {
  project: Project
  /**
   * The projects most like it.
   */
  similar: Project[]
}
/**
 * A project as a result shows it: real data and source links, and from
 * its card only made_title.
 */
export interface Project {
  id: string
  /**
   * The number its link carries, prowl.nu/p/<share>.
   */
  share: number
  /**
   * The title its latest poster, thesis or paper prints, or for a project
   * of grants alone its latest grant's; null where no source prints one.
   */
  title: string | null
  /**
   * A plain title written from its abstract where no source prints one,
   * always shown as such ("Untitled Project: <made_title>").
   */
  made_title: string | null
  /**
   * The ids of those it is filed under, the main one first.
   */
  disciplines: string[]
  /**
   * In the order the project went through them, earliest first.
   */
  records: ProjectRecord[]
}
