import { createContext, useContext, useEffect, useState } from 'react'
import { type Project } from '../api/types.ts'
import { type Source } from '../project.ts'

// The quoted phrases to highlight in results, if any.
export const Quotes = createContext<RegExp | null>(null)

// Which abstracts and lists of fellows are open on the page, by the key each has
// there, to be open again when the visitor returns to it. Each that is open
// adds itself.
export const Opened = createContext<Set<string> | null>(null)

export function useOpened(key: string, initially: boolean) {
  const opened = useContext(Opened)
  const state = useState(initially || opened?.has(key) === true)
  const [open] = state
  useEffect(() => {
    if (open) opened?.add(key)
  }, [open, opened, key])
  return state
}

// The search page's filters, for the disciplines and tags on its results.
// For disciplines: those chosen, the link to the search with one chosen or
// dropped, and what a click on that link does in place. For tags: the same
// three, where a tag's filter is its source alone and its year alone, or
// for a tag of several years its first to its last. Null on a project's page.
export const Filter = createContext<{
  chosen: string[]
  href: (id: string) => string
  toggle: (id: string) => void
  tagged: (source: Source, year: number, last?: number) => boolean
  tagHref: (source: Source, year: number, last?: number) => string
  tagToggle: (source: Source, year: number, last?: number) => void
} | null>(null)

// The names of the people on one result, as its text prints them, and
// those of them the query named.
export const PrintedNames = createContext<{ pattern: RegExp | null; named: Set<string> }>({ pattern: null, named: new Set() })

// What a click on a result's title does: opens its project's page in place.
export const OpenProject = createContext<((project: Project) => void) | null>(null)

// What a click on a name does: searches for it, on the search page in place.
// Null where names are not links.
export const NameSearch = createContext<((name: string) => void) | null>(null)
