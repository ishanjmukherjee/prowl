// Draws every project and the search page's frame as the app does, into
// drawn.db, which the server makes its pages from (see Drawn in
// backend/prerender.py). The projects are those backend/prerender.py writes as
// projects.jsonl, newest first.
//
// Usage: npm run draw
import { readFileSync, rmSync } from 'node:fs'
import { DatabaseSync } from 'node:sqlite'
import { fileURLToPath } from 'node:url'
import { build } from 'vite'

const path = (name: string) => fileURLToPath(new URL(`../${name}`, import.meta.url))
const BUILT = path('node_modules/.draw')

process.env.NODE_ENV = 'production'
// Minified, since the search page's script goes into its HTML as built here.
await build({ root: path('.'), logLevel: 'warn', build: { ssr: 'src/draw.tsx', outDir: BUILT, emptyOutDir: true, minify: true } })
const { card, frame, search } = await import(`${BUILT}/draw.js`)

const projects = readFileSync(path('projects.jsonl'), 'utf8')
  .trim()
  .split('\n')
  .map((line) => JSON.parse(line))
rmSync(path('drawn.db'), { force: true })
const db = new DatabaseSync(path('drawn.db'))
db.exec('CREATE TABLE frame (html); CREATE TABLE cards (share INTEGER PRIMARY KEY, open, closed); CREATE TABLE search (projects, script); BEGIN')
for (const html of frame(projects[0], projects[1])) db.prepare('INSERT INTO frame VALUES (?)').run(html)
db.prepare('INSERT INTO search VALUES (?, ?)').run(projects.length, search(projects.length, projects))
const add = db.prepare('INSERT INTO cards VALUES (?, ?, ?)')
for (const p of projects) add.run(p.share, card(p, true), card(p, false))
db.exec('COMMIT')
db.close()
console.log(`drew ${projects.length} projects`)
