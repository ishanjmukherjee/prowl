import { type Trouble } from './api/request.ts'

// What is said while an answer can't be had: only what is known, with the
// details in the console. It takes the place of the count of results and is
// set as that is. The region it is announced from is always on the page, since
// screen readers may miss one that comes with its words in it.
export function TroubleNotice({ trouble, onAgain }: { trouble: Trouble | null; onAgain: () => void }) {
  return (
    <div role="status" className={trouble ? 'tally' : undefined}>
      {trouble === 'slow' && <p className="notice">This is taking longer than usual…</p>}
      {trouble === 'retrying' && <p className="notice error">Couldn’t connect. Trying again…</p>}
      {trouble === 'stopped' && (
        <p className="notice error">
          Couldn’t connect. <button onClick={onAgain}>Try again</button>
        </p>
      )}
      {trouble === 'broken' && <p className="notice error">Something went wrong on our end.</p>}
    </div>
  )
}
