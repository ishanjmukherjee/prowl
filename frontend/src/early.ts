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
