import { expect, test } from 'vitest'
import { render } from '../../scripts/api-types.ts'
import schema from './schema.json'
import types from './types.ts?raw'

test('types.ts is current with schema.json', async () => {
  expect(await render(schema as Parameters<typeof render>[0]), 'run npm run types').toBe(types)
})
