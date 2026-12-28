// Before React.
import './resume.ts'
import { StrictMode } from 'react'
import { createRoot, hydrateRoot } from 'react-dom/client'
import '@fontsource-variable/instrument-sans'
import './index.css'
import { type ProjectResponse } from './api/types.ts'
import { App } from './App.tsx'
import { projectNumber } from './project.ts'

declare global {
  interface Window {
    // What the server drew a project's page from, where it did (see
    // backend/prerender.py).
    drawn?: ProjectResponse
    // The button of that page last pressed before the app had come.
    pressed?: HTMLButtonElement | null
  }
}

const root = document.getElementById('root')!
// A visitor who went forward to a search while the app was on its way has the
// project still on screen but not in the address.
if (window.drawn && projectNumber(window.location.pathname))
  hydrateRoot(
    root,
    <StrictMode>
      <App drawn={window.drawn} />
    </StrictMode>,
  )
else
  createRoot(root).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
