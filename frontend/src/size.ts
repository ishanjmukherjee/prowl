// How many projects the index holds, which the server writes in the page's
// head; NaN where another server serves the page, as Vite's does.
export const PROJECTS = Number(document.querySelector<HTMLMetaElement>('meta[name="projects"]')?.content)
