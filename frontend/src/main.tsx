import { StrictMode } from 'react'
import { createRoot, hydrateRoot } from 'react-dom/client'
import '@fontsource-variable/instrument-sans'
import './index.css'
import { type ProjectResponse, type SearchResponse } from './api/types.ts'
import { App } from './App.tsx'
import { projectNumber } from './project.ts'

declare global {
  interface Window {
    // What the server drew a project's page from, where it did (see
    // backend/prerender.py).
    drawn?: ProjectResponse
    // The address the search page's frame was shown for, where it was (see
    // search/frame.ts).
    framed?: string | null
    // What that frame's results were drawn from, where it has any.
    newest?: SearchResponse | null
    // The button of a drawn page last pressed before the app had come.
    pressed?: HTMLButtonElement | null
  }
}

const root = document.getElementById('root')!
const app = (
  <StrictMode>
    <App drawn={window.drawn} />
  </StrictMode>
)
const { pathname, href } = window.location
// A visitor who went back or forward to another search or a project while the
// app was on its way has a page on screen that is not the address's.
if (window.framed === href || (window.drawn && projectNumber(pathname))) hydrateRoot(root, app)
else {
  // What was left on that page is not for this one.
  window.framed = window.newest = null
  createRoot(root).render(app)
}
// From here on React holds what is pressed until it can answer it, and the app
// says for itself what goes wrong.
window.onclick = window.onerror = null
