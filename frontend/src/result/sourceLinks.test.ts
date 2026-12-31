import { describe, expect, test } from 'vitest'
import { fixtureRecord } from './fixtures.ts'
import { thesisLink } from './sourceLinks.ts'

describe('thesisLink', () => {
  test("links an MMSS thesis's own file in the library", () => {
    const t = fixtureRecord('econ-2012-009', 'mmss-2012-012', 'thesis')
    expect(thesisLink(t, false)).toMatchObject({ href: t.url, label: 'Thesis 2012 in the MMSS library', pdf: true })
    expect(thesisLink(t, true).label).toBe('Thesis in the MMSS library')
    expect(t.url).toMatch(/\/Shared\/.+\.pdf$/)
  })

  test("links the library's front page where it has no paper", () => {
    const t = fixtureRecord('econ-2005-015', 'mmss-2005-002', 'thesis')
    expect(thesisLink(t, false)).toMatchObject({ href: t.url, label: 'MMSS thesis library (paper unavailable)', pdf: false })
    expect(t.url).toMatch(/\/Thesis%20Library%20Public\/$/)
  })
})
