import { type Project, type ProjectRecord } from '../project.ts'
import data from './fixtures.json'

// Real projects as /api/project and /api/search return them, chosen for the
// duplicates a result's card folds together and for the near misses it
// leaves apart. Written by dumping search.public over the corpus.
const projects = data as unknown as Record<string, Project>

export function project(id: string): Project {
  const p = projects[id]
  if (!p) throw new Error(`no fixture ${id}`)
  return p
}

export function record(projectId: string, recordId: string): ProjectRecord {
  const r = project(projectId).records.find((x) => x.id === recordId)
  if (!r) throw new Error(`no record ${recordId} in fixture ${projectId}`)
  return r
}
