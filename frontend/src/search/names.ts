// The names the search box completes, as people.People.completions lists
// them, likeliest first: each with its words as typed for matching, how many
// letters of its first word alone must be typed before it is completed (null
// for never), and whether that word typed whole starts a completion.
type Name = { text: string; key: string; alone: number | null; whole: boolean }
export type NameIndex = { list: Name[]; keys: Set<string>; words: Set<string> }
let download: Promise<Response> | null = null
let names: Promise<NameIndex | null> | null = null

// Starts downloading the names, once, when a search box is first focused. At
// a low priority, as the first search is (see early.ts), or on a slow link
// they would come before its results.
export function fetchNames() {
  if (!download) {
    download = fetch('/api/names', { priority: 'low' })
    // loadNames reports a failure.
    download.catch(() => {})
  }
  return download
}

// How many names are prepared between chances for the page to respond.
const SLICE = 2000

// Prepares the names, once, for completion(); a failure is tried again the
// next time.
export function loadNames() {
  names ??= (async () => {
    try {
      const resp = await fetchNames()
      if (!resp.ok) throw new Error(`/api/names returned ${resp.status}`)
      const data: { names: [string, number | null, boolean][] } = await resp.json()
      const index: NameIndex = { list: [], keys: new Set(), words: new Set() }
      for (let i = 0; i < data.names.length; i += SLICE) {
        await new Promise((done) => setTimeout(done))
        for (const [text, alone, whole] of data.names.slice(i, i + SLICE)) {
          const words = nameWords(text)
          const key = words.join(' ')
          index.list.push({ text, key, alone, whole })
          index.keys.add(key)
          for (const word of words) index.words.add(word)
        }
      }
      return index
    } catch (e) {
      console.error(e)
      download = names = null
      return null
    }
  })()
  return names
}

// A text's words as people.query_words finds them, which the names were
// matched by: apostrophes dropped ("O'Brien" is "obrien"), accents and case
// folded away, split at anything else that is not a letter or digit.
function nameWords(s: string): string[] {
  const folded = s
    .replace(/['\u2019]/g, '')
    .normalize('NFKC')
    .replace(/[\u2018\u02bc]/g, "'")
    .normalize('NFKD')
    .replace(/[\u0080-\u{10ffff}]/gu, '')
    .toLowerCase()
  return folded.match(/[a-z0-9]+/g) ?? []
}

// The rest of the name being typed at the end of a query, and the whole name,
// or null when none is offered (see people.People.completions for the rules
// it follows):
// - The last two or three words begin a name, as "chris l" begins Chris Luey,
//   and the first of them may start a completion when typed whole. Words
//   that are already a whole name are not completed into a longer one.
// - Or the last word alone begins a name's first word, has as many letters as
//   that name's first word needs, and stands after a space, not after a word
//   of some name: "welt" begins Welteroth Liana, but "Liz Gerbe" is not Liz
//   Gerber Jessica.
// Nothing is offered right after a whole name and the start of another word
// ("Richard Ashley m" is not Ashley Mills), in a query with quotes, or where
// the query does not end in a letter or digit.
export function completion(value: string, names: NameIndex): { rest: string; name: string } | null {
  if (!value || /["\u201c\u201d]/.test(value) || !/[\p{L}\p{N}]/u.test(value.slice(-1))) return null
  const words = nameWords(value)
  if (words.length === 0) return null
  if (words.length >= 3 && names.keys.has(words.slice(-3, -1).join(' '))) return null
  let found: Name | undefined
  let tail = ''
  for (const n of [3, 2]) {
    if (words.length < n) continue
    tail = words.slice(-n).join(' ')
    found = names.list.find((name) => name.key.startsWith(tail))
    if (!found) continue
    if (names.keys.has(tail) || !found.whole) return null
    break
  }
  if (!found) {
    tail = words[words.length - 1]
    const own = nameWords(value.split(/\s+/).pop()!)
    if (own.length !== 1 || (words.length >= 2 && names.words.has(words[words.length - 2]))) return null
    found = names.list.find(
      (name) => name.alone !== null && tail.length >= name.alone && name.key.startsWith(tail) && name.key !== tail,
    )
    if (!found) return null
  }
  // Where in the name what was typed ends, by the same folding.
  for (let i = 1; i <= found.text.length; i++) {
    if (/[\p{L}\p{N}]/u.test(found.text[i - 1]) && nameWords(found.text.slice(0, i)).join(' ') === tail) {
      return { rest: found.text.slice(i), name: found.text }
    }
  }
  return null
}
