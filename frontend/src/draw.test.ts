import { expect, test } from 'vitest'
import { card, frame, whole } from './draw.tsx'
import data from './result/fixtures.json'
import { fixture } from './result/fixtures.ts'

const [a, b, ...rest] = Object.keys(data).map(fixture)

test('a page put together from its frame and cards is the page as the app draws it', () => {
  const [before, between, after] = frame(a, b)
  for (const project of rest)
    expect(before + card(project, true) + between + card(a, false) + card(b, false) + after).toBe(whole(project, [a, b]))
  expect(before + card(a, true) + after).toBe(whole(a, []))
})

test('a card names its student and the advisor of every stage once', () => {
  const text = card(fixture('surg-2012-031'), true).replace(/<[^>]*>/g, ' ')
  for (const name of ['Ewain Gwynne', 'Elton Hsu', 'Valentino Tosatti']) expect(text.split(name).length - 1, name).toBe(1)
  expect(text.replace(/\s+/g, ' ')).toContain('Also advised by Valentino Tosatti')
})
