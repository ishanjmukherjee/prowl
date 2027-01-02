import { describe, expect, test } from 'vitest'
import { fixture } from './fixtures.ts'
import { added, byline, bylined, expoEntries, sections, type Student, writings } from './sections.ts'

const theses = (id: string) => fixture(id).records.filter((r) => r.kind === 'thesis')
const papers = (id: string) => fixture(id).records.filter((r) => r.kind === 'paper')

describe('sections', () => {
  test('shows a poster listed twice once, with the advisor one listing names', () => {
    const [mahler, ...rest] = sections(expoEntries(fixture('surg-2019-169').records))
    expect(rest).toEqual([])
    expect(mahler.entries!.map((e) => e.id)).toEqual(['expo-2020-069', 'expo-2020-082'])
    expect(mahler.students).toEqual([{ name: 'Isabella Spinelli', advisors: ['Jesse Rosenberg'] }])
  })

  test('shows a poster listed once per presenter once, with both presenters', () => {
    const parts = sections(expoEntries(fixture('surg-2024-211').records))
    expect(parts.map((s) => s.label)).toEqual(['Presented at Expo 2025', 'Presented at Expo 2026'])
    expect(parts[1].students.map((x) => x.name)).toEqual(['Leisly Bahena', 'Alexandria Snyder'])
  })
})

describe('writings', () => {
  test('shows a thesis two departments list once, under both', () => {
    const [thesis, ...rest] = writings(theses('econ-2005-015'), [])
    expect(rest).toEqual([])
    expect(thesis.label).toBe('Economics and MMSS thesis 2005')
    expect(thesis.students).toEqual([{ name: 'Christopher Nakutis', advisors: [] }])
  })

  test('takes the advisors from whichever listing names them', () => {
    const [thesis] = writings(theses('econ-2012-009'), [])
    expect(thesis.students).toEqual([{ name: 'Greg Smith', advisors: ['Igal Hendel', 'Mark Witte'] }])
  })

  test('shows each paper as its own section', () => {
    const parts = writings([], papers('surg-2013-031'))
    expect(parts.map((s) => s.label)).toEqual(['Published in NURJ 2015'])
  })
})

describe('byline', () => {
  test('names shared advisors once', () => {
    const [, poster] = sections(expoEntries(fixture('surg-2024-211').records))
    expect(byline(poster.students)).toBe('Leisly Bahena and Alexandria Snyder, advised by Marco Gallio')
  })

  test('names differing advisors with each student, those with advisors first', () => {
    expect(
      byline([
        { name: 'A', advisors: [] },
        { name: 'B', advisors: ['X'] },
      ]),
    ).toBe('B (advised by X) and A')
  })
})

describe('a byline and what the stages add to it', () => {
  const x = (name: string, ...advisors: string[]): Student => ({ name, advisors })
  // The byline of a project by these people, then what each stage adds.
  const said = (names: string[], ...stages: Student[][]) => {
    const top = bylined(names, stages)
    return [byline(top), ...stages.map((s) => added(s, top))]
  }

  test('say a student and their advisor once', () => {
    expect(said(['A'], [x('A', 'X')], [x('A', 'X')], [x('A')])).toEqual(['A, advised by X', null, null, null])
  })

  test('give an advisor of one stage there', () => {
    expect(said(['A'], [x('A', 'X')], [x('A', 'X', 'Y')])).toEqual(['A, advised by X', null, 'Also advised by Y'])
  })

  test('leave advisors to the stages where they have none in common', () => {
    expect(said(['A'], [x('A', 'X')], [x('A', 'Y')])).toEqual(['A', 'Advised by X', 'Advised by Y'])
  })

  test('give who joined at a stage, and their advisors where they are others', () => {
    expect(said(['A'], [x('A', 'X')], [x('A', 'X'), x('B', 'X')])).toEqual(['A, advised by X', null, 'With B'])
    expect(said(['A'], [x('A', 'X')], [x('A', 'X'), x('B', 'Y')])).toEqual(['A, advised by X', null, 'With B, advised by Y'])
    expect(said(['A'], [x('A', 'X')], [x('A', 'X', 'Y'), x('B', 'X', 'Y')])).toEqual(['A, advised by X', null, 'With B, also advised by Y'])
  })

  test('name the students of a stage that only some took part in', () => {
    expect(said(['A', 'B'], [x('A', 'X'), x('B', 'X')], [x('B', 'X')], [x('A', 'X', 'Y')])).toEqual([
      'A and B, advised by X',
      null,
      'B',
      'A, also advised by Y',
    ])
  })

  test('keep students with advisors of their own apart', () => {
    expect(said(['A', 'B'], [x('A', 'X'), x('B', 'Y')])).toEqual(['A (advised by X) and B (advised by Y)', null])
  })

  test('give a team one advisor where only some of them had another', () => {
    expect(said(['A', 'B'], [x('A', 'X'), x('B', 'X')], [x('A', 'X', 'Y'), x('B', 'X')])).toEqual([
      'A and B, advised by X',
      null,
      'A (also advised by Y) and B',
    ])
  })
})
