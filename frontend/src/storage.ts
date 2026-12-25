declare global {
  interface Window {
    kept?: Map<string, string>
  }
}

// What the tab keeps in sessionStorage: the query log's visit and search
// numbers (see telemetry.ts) and a feedback draft. Where the browser refuses
// storage, it lasts until the page is left, on window because early.ts is
// built apart from the app and has its own copy of this module.
const kept = (window.kept ??= new Map())

export function recall(key: string) {
  try {
    return window.sessionStorage.getItem(key) ?? kept.get(key) ?? null
  } catch {
    return kept.get(key) ?? null
  }
}

export function keep(key: string, value: string) {
  kept.set(key, value)
  try {
    window.sessionStorage.setItem(key, value)
  } catch {
    // Kept in memory alone.
  }
}

export function randomId() {
  // randomUUID needs a secure page, which a phone on the dev server lacks.
  const bytes = () =>
    Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0'))
  return crypto.randomUUID?.() ?? bytes().join('')
}
