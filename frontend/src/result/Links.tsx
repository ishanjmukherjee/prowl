import { type SourceLink } from './sourceLinks.ts'

export function ExternalIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" />
    </svg>
  )
}

// Adobe's small PDF file icon, which Adobe offers for links to PDFs
// (adobe.com/legal/permissions/icons-web-logos.html), redrawn from its 24px
// original: the page, its fold and Acrobat's mark, traced as one line. Drawn
// in the link's color, not Adobe's.
function PdfIcon() {
  return (
    <svg className="pdf" viewBox="3.5 0.5 17 22" role="img" aria-label="(PDF)">
      <path d="M5.5 0.5H15.7L20.5 5.3V20.5A2 2 0 0 1 18.5 22.5H5.5A2 2 0 0 1 3.5 20.5V2.5A2 2 0 0 1 5.5 0.5Z" />
      <path className="fold" d="M15.7 0.5L20.5 5.3" />
      <path className="mark" d="M10.1 14.3C9.65 14.76 8.39 15.24 7.8 15.38C7.21 15.51 6.69 15.41 6.55 15.1C6.41 14.79 6.59 13.93 6.95 13.53C7.31 13.12 8.15 12.89 8.7 12.7C9.25 12.51 9.75 13 10.22 12.4C10.7 11.8 11.56 9.87 11.57 9.12C11.59 8.38 10.23 8.62 10.3 7.92C10.37 7.23 11.58 5 12 4.95C12.42 4.9 12.77 6.78 12.8 7.62C12.83 8.47 12.17 9.2 12.2 10C12.23 10.8 12.77 12.11 12.97 12.43C13.18 12.74 13.13 12.07 13.4 11.9C13.67 11.73 13.83 11.27 14.6 11.4C15.37 11.53 17.58 12.32 18 12.7C18.42 13.08 17.6 13.55 17.1 13.7C16.6 13.85 15.8 13.8 15 13.6C14.2 13.4 13.05 12.66 12.3 12.5C11.55 12.34 10.84 12.32 10.47 12.62C10.11 12.93 10.55 13.84 10.1 14.3Z" />
    </svg>
  )
}

// A row of links to sources, each opening in a new tab.
export function Links({ links }: { links: SourceLink[] }) {
  if (!links.length) return null
  return (
    <div className="links">
      {links.map((l) => (
        <a
          key={`${l.record} ${l.link}`}
          href={l.href}
          target="_blank"
          rel="noreferrer"
          data-link={l.link}
          data-record={l.record}
        >
          {l.label} {l.pdf && <PdfIcon />} <ExternalIcon />
        </a>
      ))}
    </div>
  )
}
