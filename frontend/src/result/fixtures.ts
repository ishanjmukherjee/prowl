import { Ajv2020 } from 'ajv/dist/2020.js'
import schema from '../api/schema.json'
import data from './fixtures.json'
import { type Project, type ProjectRecord } from '../api/types.ts'

// Real projects as /api/project and /api/site/search return them, chosen for the
// duplicates a result's card folds together and for the near misses it
// leaves apart. The backend's responses module writes them from the corpus,
// and its test_responses fails while they are out of date. Each is checked
// here against the schema the types are generated from, so the cast holds.
const ajv = new Ajv2020({ allErrors: true })
ajv.addSchema(schema, 'api')
const isProject = ajv.getSchema('api#/$defs/Project')!
for (const [id, p] of Object.entries(data))
  if (!isProject(p)) throw new Error(`fixture ${id} is not a Project: ${ajv.errorsText(isProject.errors)}`)
const projects = data as unknown as Record<string, Project>

export function fixture(id: string): Project {
  const p = projects[id]
  if (!p) throw new Error(`no fixture ${id}`)
  return p
}

// A fixture's record, which must be of the kind given.
export function fixtureRecord<K extends ProjectRecord['kind']>(
  projectId: string,
  recordId: string,
  kind: K,
): Extract<ProjectRecord, { kind: K }> {
  const r = fixture(projectId).records.find((x) => x.id === recordId)
  if (r?.kind !== kind) throw new Error(`no ${kind} ${recordId} in fixture ${projectId}`)
  return r as Extract<ProjectRecord, { kind: K }>
}
