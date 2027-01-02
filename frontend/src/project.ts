import { type AyUrgGrant, type Project, type ProjectRecord, type SurgGrant, type Thesis } from './api/types.ts'

export type Grant = SurgGrant | AyUrgGrant

// The number of the project whose page a path is, or undefined for any other
// page, and what the API answers for it.
export const projectNumber = (path: string) => path.match(/^\/p\/(\d+)\/?$/)?.[1]
export const projectUrl = (number: string) => `/api/project/${number}`

// The source filters, as they read and in their order.
export const SOURCES = [
  ['surg', 'Summer grants'],
  ['ay_urg', 'School-year grants'],
  ['expo', 'Expo projects'],
  ['theses', 'Honors theses'],
  ['nurj', 'Journal papers'],
  ['leopold', 'Leopold history fellows'],
] as const
export type Source = (typeof SOURCES)[number][0]

// The years any record falls in: the oldest thesis is from 1980.
export const FIRST_YEAR = 1980
export const LAST_YEAR = 2026
// Newest first, as the year dropdowns list them.
export const YEARS = Array.from({ length: LAST_YEAR - FIRST_YEAR + 1 }, (_, i) => LAST_YEAR - i)
// What tags and links call each source.
export const SOURCE_NAMES: Record<ProjectRecord['source'], string> = {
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
export const department = (t: Thesis) => DEPARTMENTS[t.department] ?? t.department

// What a project whose sources print no title is called: on the result
// itself, as its heading; inside a project, a section says only "untitled".
const UNTITLED = 'Untitled Project'
// A project's name where it has no printed title: "Untitled Project", and
// what it is about when it has a made title.
export const untitled = (project: Project) => (project.made_title ? `${UNTITLED}: ${project.made_title}` : UNTITLED)

// A fellowship's or AY URG grant's academic year, as "2019–20".
export const academicYear = (r: { academic_year: string }) => r.academic_year.replace('-', '–')
