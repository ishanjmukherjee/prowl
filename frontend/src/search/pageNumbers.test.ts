import { expect, test } from 'vitest'
import { pageNumbers } from './pageNumbers.ts'

test('the pages after this one are in order, and those before spread back to the first', () => {
  expect(pageNumbers(1, 260, 9)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9])
  expect(pageNumbers(100, 260, 9)).toEqual([1, 26, 51, 75, 100, 101, 102, 103, 104])
  expect(pageNumbers(3, 3, 9)).toEqual([1, 2, 3])
})

test('past the strong matches, the last page of them is among the numbers', () => {
  expect(pageNumbers(100, 260, 9, 3)).toEqual([1, 3, 51, 75, 100, 101, 102, 103, 104])
  expect(pageNumbers(100, 260, 9, 98)).toEqual([1, 26, 51, 98, 100, 101, 102, 103, 104])
  expect(pageNumbers(4, 260, 4, 3)).toEqual([1, 3, 4, 5])
  expect(pageNumbers(2, 260, 4, 1)).toEqual([1, 2, 3, 4])
})

test('whatever the strong page, the numbers are as many as fit, each once and in order', () => {
  // Asserted once, as an expect for each of so many would take seconds.
  const wrong: object[] = []
  for (let span = 1; span <= 9; span++)
    for (let pages = 2; pages <= 30; pages++)
      for (let page = 1; page <= pages; page++)
        for (let strong = 1; strong <= pages; strong++) {
          const numbers = pageNumbers(page, pages, span, strong)
          const ordered = numbers.every((n, i) => i === 0 || n > numbers[i - 1])
          const marked = strong >= page || span < 4 || numbers.includes(strong)
          if (!ordered || !marked || numbers.length !== Math.min(span, pages) || !numbers.includes(page))
            wrong.push({ span, pages, page, strong, numbers })
        }
  expect(wrong).toEqual([])
})
