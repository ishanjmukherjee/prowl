import { describe, expect, test } from 'vitest'
import { fixture, fixtureRecord } from './result/fixtures.ts'
import { list, namePattern, nearTitle, quotePattern, sameAbstract, sameName, sameTitle } from './text.ts'

describe('sameTitle', () => {
  test('ignores case and punctuation', () => {
    const sds3 = fixture('surg-2013-031')
    expect(sameTitle(fixtureRecord(sds3.id, 'expo-2014-041', 'presentation').title, sds3.title)).toBe(true)
  })

  test('tells a renamed stage apart', () => {
    const sds3 = fixture('surg-2013-031')
    expect(sameTitle(fixtureRecord(sds3.id, 'surg-2013-031', 'grant').title, sds3.title)).toBe(false)
  })
})

describe('nearTitle', () => {
  test('takes a plural for the singular', () => {
    expect(nearTitle(fixtureRecord('surg-2017-177', 'surg-2017-177', 'grant').title, fixture('surg-2017-177').title)).toBe(true)
  })

  test('takes one article for another', () => {
    expect(nearTitle('A History of Laughter', 'The History of Laughter')).toBe(true)
  })

  test('tells apart titles of different lengths', () => {
    const p = fixture('econ-2005-015')
    expect(nearTitle(fixtureRecord(p.id, 'econ-2005-015', 'thesis').title, fixtureRecord(p.id, 'mmss-2005-002', 'thesis').title)).toBe(
      false,
    )
  })

  test('tells apart a word more than two letters longer', () => {
    expect(nearTitle('Mapping the Brain', 'Mapping the Brainstem')).toBe(false)
  })
})

describe('sameAbstract', () => {
  test('finds a poster abstract trimmed into its paper', () => {
    const p = fixture('surg-2013-031')
    const poster = fixtureRecord(p.id, 'expo-2014-041', 'presentation').listings[0].abstract
    const paper = fixtureRecord(p.id, 'nurj:issuu-nurj_master_3.31.15-09', 'paper').abstract!
    expect(poster).not.toBe(paper)
    expect(sameAbstract(poster, paper)).toBe(true)
  })

  test('keeps apart an abstract rewritten for the thesis', () => {
    // A little over half the shorter's trigrams are in the longer: one
    // project, but each text says enough of its own to be shown.
    const p = fixture('expo-2018-020')
    const poster = fixtureRecord(p.id, 'expo-2018-020', 'presentation').listings[0].abstract
    const thesis = fixtureRecord(p.id, 'polisci-2018-001', 'thesis').abstract!
    expect(sameAbstract(poster, thesis)).toBe(false)
  })

  test('finds nothing in text too short for a trigram', () => {
    expect(sameAbstract('Two words', 'Two words')).toBe(false)
  })
})

describe('sameName', () => {
  test('takes a short first name for the long', () => {
    expect(sameName('Chris Nakutis', 'Christopher Nakutis')).toBe(true)
  })

  test('takes a name with a middle initial', () => {
    expect(sameName('Greg Smith', 'Gregory D. Smith')).toBe(true)
  })

  test('tells apart another surname', () => {
    expect(sameName('Chris Bull', 'Chris Bullock')).toBe(false)
  })
})

describe('quotePattern', () => {
  test('matches a quoted phrase across case and spacing, as a whole word', () => {
    const pattern = quotePattern('"neural network" audio')!
    expect('A Neural  Network for audio'.match(pattern)).toEqual(['Neural  Network'])
    expect('neural networks'.match(pattern)).toBeNull()
  })

  test('is null for a query with no quotes', () => {
    expect(quotePattern('neural network audio')).toBeNull()
  })
})

describe('namePattern', () => {
  test('matches the longest name first, without an affiliation', () => {
    const pattern = namePattern(['Ann Lee', 'Ann Lee Smith', 'Mark Witte (Economics)'])!
    expect('Ann Lee Smith and Mark Witte'.match(pattern)).toEqual(['Ann Lee Smith', 'Mark Witte'])
  })

  test('leaves out a surname alone', () => {
    expect(namePattern(['Hendel'])).toBeNull()
  })
})

test('list', () => {
  expect(list(['A'])).toBe('A')
  expect(list(['A', 'B'])).toBe('A and B')
  expect(list(['A', 'B', 'C'])).toBe('A, B, and C')
})
