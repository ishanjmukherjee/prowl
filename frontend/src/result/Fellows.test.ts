import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, test } from 'vitest'
import type { Fellowship } from '../api/types.ts'
import { Fellows } from './Fellows.tsx'

const fellowship = (year: number, students: string[]) =>
  ({
    id: `leopold-${year}`,
    kind: 'fellowship',
    year,
    academic_year: `${year}`,
    title: 'Silver',
    students,
    advisors: ['Ann Lee'],
  }) as unknown as Fellowship
const says = (...fellowships: Fellowship[]) =>
  renderToStaticMarkup(createElement(Fellows, { fellowships, title: 'Silver', open: false }))
    .replace(/<\/span><span>/g, ' ')
    .replace(/<li>/g, '\n')
    .replace(/<[^>]+>/g, '')

test('a faculty project says whose it is, then its students by year, and whether there is one or more', () => {
  expect(says(fellowship(2020, ['Bo Diaz']))).toMatch(/^Faculty project of Ann Lee, with student:\n.*2020.* Bo Diaz$/)
  expect(says(fellowship(2020, ['Bo Diaz', 'Cy Fox']))).toMatch(/^Faculty project of Ann Lee, with students:\n.*2020.* Bo Diaz and Cy Fox$/)
  expect(says(fellowship(2020, ['Bo Diaz']), fellowship(2021, ['Bo Diaz']))).toMatch(
    /^Faculty project of Ann Lee, with student:\n.*2021.* Bo Diaz\n.*2020.* Bo Diaz$/,
  )
  expect(says(fellowship(2020, ['Bo Diaz']), fellowship(2021, ['Cy Fox']))).toMatch(/^Faculty project of Ann Lee, with students:\n/)
})
