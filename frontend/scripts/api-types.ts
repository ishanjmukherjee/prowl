// Writes src/api/types.ts from src/api/schema.json, which the backend's
// responses module writes from the models of what the API returns.
// src/api/types.test.ts fails while types.ts is out of date.
//
// Usage: npm run types
import { readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { compile, type JSONSchema } from 'json-schema-to-typescript'

const SCHEMA = new URL('../src/api/schema.json', import.meta.url)
const TYPES = new URL('../src/api/types.ts', import.meta.url)

const BANNER = `// Written by npm run types from schema.json, which backend/responses.py
// writes. Change the models there, not this file.`

export async function render(schema: JSONSchema): Promise<string> {
  return compile(schema, 'ApiResponse', {
    bannerComment: BANNER,
    additionalProperties: false,
    style: { semi: false, singleQuote: true, printWidth: 120 },
  })
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  writeFileSync(TYPES, await render(JSON.parse(readFileSync(SCHEMA, 'utf8'))))
}
