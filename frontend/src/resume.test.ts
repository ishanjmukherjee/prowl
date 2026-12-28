// @vitest-environment happy-dom
import { expect, test, vi } from 'vitest'

// Whether messages are lost, as they are while Firefox puts the page away.
let lost = false
class Lossy extends MessageChannel {
  constructor() {
    super()
    const send = this.port2.postMessage.bind(this.port2)
    this.port2.postMessage = (message: unknown) => {
      if (!lost) send(message)
    }
  }
}

test('a page left with React’s message on its way draws again once it is back', async () => {
  // React sends messages only where there is no setImmediate, as in browsers.
  vi.stubGlobal('setImmediate', undefined)
  vi.stubGlobal('MessageChannel', Lossy)
  await import('./resume.ts')
  const { createRoot } = await import('react-dom/client')
  const div = document.createElement('div')
  const root = createRoot(div)
  root.render('one')
  await vi.waitFor(() => expect(div.textContent).toBe('one'))

  lost = true
  root.render('two')
  await new Promise((r) => setTimeout(r, 50))
  lost = false
  root.render('three')
  await new Promise((r) => setTimeout(r, 50))
  expect(div.textContent).toBe('one')

  window.dispatchEvent(Object.assign(new Event('pageshow'), { persisted: true }))
  await vi.waitFor(() => expect(div.textContent).toBe('three'))
  root.render('four')
  await vi.waitFor(() => expect(div.textContent).toBe('four'))
})
