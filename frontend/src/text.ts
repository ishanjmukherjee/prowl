// A count and its noun, "1 result" or "1,204 results".
export function counted(n: number, one: string, many = `${one}s`) {
  return `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`
}

// The index's size as the site gives it, "7,800": rounded down to a hundred so
// that it holds as projects are added. backend/preview.py's shown rounds the
// same way for link previews.
export function indexSize(projects: number) {
  return (Math.floor(projects / 100) * 100).toLocaleString('en-US')
}

// Names as a sentence lists them: "A and B", "A, B, and C".
export function list(names: string[]) {
  if (names.length <= 2) return names.join(' and ')
  return `${names.slice(0, -1).join(', ')}, and ${names[names.length - 1]}`
}

// Whether two titles are one however they are capitalized or punctuated.
export function sameTitle(a: string | null, b: string | null) {
  const key = (t: string | null) => (t?.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []).join(' ')
  return key(a) === key(b)
}

// Whether two titles of a project are one but for an article or an ending:
// "A History of Laughter" and "The History of Laughter", "Small Business
// in Poor Urban Communities" and "Small Businesses in...".
export function nearTitle(a: string | null, b: string | null) {
  const words = (t: string | null) =>
    (t?.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []).filter((w) => !['a', 'an', 'the'].includes(w))
  const [x, y] = [words(a), words(b)]
  return (
    x.length === y.length &&
    x.every((w, i) => (w.startsWith(y[i]) || y[i].startsWith(w)) && Math.abs(w.length - y[i].length) <= 2)
  )
}

// Whether two abstracts are one, perhaps one trimmed from the other: most of
// the shorter's word trigrams are in the longer.
export function sameAbstract(a: string, b: string) {
  const [x, y] = [trigrams(a), trigrams(b)].sort((p, q) => p.size - q.size)
  if (!x.size) return false
  let shared = 0
  for (const t of x) if (y.has(t)) shared++
  return shared / x.size >= 0.6
}

function trigrams(text: string) {
  const words = text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []
  return new Set(words.slice(2).map((w, i) => `${words[i]} ${words[i + 1]} ${w}`))
}

// Whether two spellings of a name are one person's as listings write them:
// the same surname and one first name the start of the other ("Chris Bull",
// "Christopher Bull").
export function sameName(a: string, b: string) {
  const [fa, ...ra] = a.split(' ')
  const [fb, ...rb] = b.split(' ')
  return ra.at(-1) === rb.at(-1) && (fa.startsWith(fb) || fb.startsWith(fa))
}

export function sameSet(a: string[], b: string[]) {
  return a.length === b.length && a.every((x) => b.includes(x))
}

// The quoted phrases of a query, found as the backend finds them (see
// search.py): ignoring case and runs of whitespace, and not inside a longer
// word at either end. One pattern matches any of them, for highlighting.
const QUOTED = /["\u201c\u201d]([^"\u201c\u201d]*)["\u201c\u201d]/g
const WORD = /[\p{L}\p{N}_]/u

export function quotePattern(query: string): RegExp | null {
  const phrases = [...query.matchAll(QUOTED)].flatMap(([, phrase]) => {
    const words = phrase.split(/\s+/).filter(Boolean)
    if (!words.length) return []
    const start = WORD.test(words[0][0]) ? '(?<![\\p{L}\\p{N}_])' : ''
    const end = WORD.test(words[words.length - 1].slice(-1)) ? '(?![\\p{L}\\p{N}_])' : ''
    return [start + words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+') + end]
  })
  return phrases.length ? new RegExp(phrases.join('|'), 'giu') : null
}

// A person's name as it is searched for: without an advisor's affiliation.
const bare = (name: string) => name.replace(/\s*\([^)]*\)\s*$/, '').trim()

// The names a result's text prints, longest first, as one pattern. A name of
// one word (an advisor some list names by surname alone) is left out, since
// a search for it would find everyone of that surname.
export function namePattern(names: string[]): RegExp | null {
  const people = [...new Set(names.map(bare))].filter((n) => n.split(/\s+/).length > 1)
  if (!people.length) return null
  people.sort((a, b) => b.length - a.length)
  const escaped = people.map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
  return new RegExp(`(?<![\\p{L}\\p{N}])(?:${escaped.join('|')})(?![\\p{L}\\p{N}])`, 'gu')
}
