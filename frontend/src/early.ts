import { send } from './api/request.ts'
import { projectNumber, projectUrl } from './project.ts'
import { apiUrl, readUrl } from './search/query.ts'
import { searchHeaders } from './telemetry.ts'

// Sends the page's first request to the API while the app is still on its
// way. The build writes this into the HTML itself (see vite.config.ts), and
// load in api/request.ts takes the answer over. In index.html it comes after
// the viewport's tag, without which a phone reports a window 980 px wide, and
// before the styles, which it would otherwise wait for. It is sent at a low
// priority, so that on a slow link the answer doesn't hold up the app, without
// which nothing is drawn.
const number = projectNumber(window.location.pathname)
window.early = number ? send(projectUrl(number), {}, 'low') : send(apiUrl(readUrl()), searchHeaders('load'), 'low')
// A failure is for load to find.
window.early.answer.catch(() => {})

// WebKit keeps a page that was left before the app came, and on Back shows it
// as it was, without fetching the app again; so does Chromium where the app
// couldn't be had. The page would never answer, so it is loaded again, but not
// while the server can't be reached: it can still be read. An app that came has
// taken the request above (see load).
window.onpageshow = async (e) => {
  if (!e.persisted || !window.early) return
  const health = await fetch('/api/health').catch(() => null)
  if (health?.ok) window.location.reload()
}
