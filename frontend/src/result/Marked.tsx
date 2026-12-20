import { useContext } from 'react'
import { NameSearch, PrintedNames, Quotes } from './context.ts'

// Text that names people, each name a link to the search for it, marked
// where the query named them; the rest marked as Marked marks it.
export function People({ text }: { text: string }) {
  const { pattern, named } = useContext(PrintedNames)
  const search = useContext(NameSearch)
  if (!pattern) return <Marked text={text} />
  const parts: React.ReactNode[] = []
  let last = 0
  for (const m of text.matchAll(pattern)) {
    const name = m[0]
    parts.push(<Marked key={`t${last}`} text={text.slice(last, m.index)} />)
    parts.push(
      <a
        key={m.index}
        className="name"
        href={`/?${new URLSearchParams({ q: name })}`}
        // A name is not one of the result's links: following it is a search,
        // logged as one, not a click on the result.
        onAuxClick={(e) => e.stopPropagation()}
        onClick={(e) => {
          e.stopPropagation()
          if (!search || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
          e.preventDefault()
          search(name)
        }}
      >
        {named.has(name) ? <mark>{name}</mark> : <Marked text={name} />}
      </a>,
    )
    last = m.index + name.length
  }
  parts.push(<Marked key={`t${last}`} text={text.slice(last)} />)
  return parts
}

// Text with each quoted phrase in it marked, as find in page does.
export function Marked({ text }: { text: string }) {
  const pattern = useContext(Quotes)
  if (!pattern) return text
  const parts: React.ReactNode[] = []
  let last = 0
  for (const m of text.matchAll(pattern)) {
    if (!m[0]) continue
    parts.push(text.slice(last, m.index), <mark key={m.index}>{m[0]}</mark>)
    last = m.index + m[0].length
  }
  parts.push(text.slice(last))
  return parts
}
