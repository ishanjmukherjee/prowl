import { feedbackForm } from '../feedback/answers.ts'
import { counted } from '../text.ts'
import { type Sort, SORTS } from './query.ts'
import { corrected, countLine, part, reading, type Shown } from './shown.ts'

// What is said over a search's results: how many there are and how the
// search read the query, or that none match, with the order they come in.
// It is said beside the count, where it moves nothing as the visitor types.
export function Tally({
  view,
  intro,
  onMatched,
  onTyped,
  onWeaker,
  onSort,
}: {
  view: Shown
  // Whether the count says what the site is, as nothing else on the page does.
  intro: boolean
  // Searches for the query as the search read it, or as typed.
  onMatched: (q: string) => void
  onTyped: () => void
  // Shows the weaker matches too, or leaves them out.
  onWeaker: (all: boolean) => void
  onSort: (sort: Sort) => void
}) {
  const { total, weaker, after, filed, offset, browsing, query } = view
  const count = countLine(view, intro)
  const said = reading(view)
  // Each word the search matched in place of the visitor's slanted and
  // heavier, so that the eye finds what differs.
  const { pieces, q } = corrected(view.read)
  const matched = <button onClick={() => onMatched(q)}>{pieces.map(([w, as], i) => (as ? <em key={i}>{as}</em> : w))}</button>
  // After a count; stop says whether more follows it in the sentence's place.
  const readAs = (stop: boolean) => {
    if (said === null) return stop ? '.' : ''
    if (said === 'mean') return <>. Did you mean {matched}?</>
    return (
      <>
        {' '}
        for {matched}
        {stop && '.'}
      </>
    )
  }
  const instead = said === 'for' && (
    <span className="instead">
      Search instead for <button onClick={onTyped}>{view.read.q}</button>
    </span>
  )
  return (
    <>
      {count === null && said !== null && (
        <p className="notice">
          {said === 'mean' ? <>Did you mean {matched}?</> : <>Searched for {matched}</>}
          {instead}
        </p>
      )}
      {count !== null && (
        <div className="tally">
          <p className="notice">
            {count}
            {after ? (
              <>
                {readAs(true)} <button onClick={() => onWeaker(false)}>Leave them out</button>
              </>
            ) : (
              readAs(false)
            )}
            {instead}
          </p>
          {!browsing && (
            <div className="sort" role="group" aria-label="Order of results">
              {SORTS.map(([value, label]) => (
                <button key={value} aria-pressed={query.sort === value} onClick={() => query.sort !== value && onSort(value)}>
                  {label}
                </button>
              ))}
            </div>
          )}
        </div>
      )}
      {total === 0 && weaker === 0 && (
        <p className="notice">
          No projects match. Try different words or widen the filters, or{' '}
          <button onClick={() => feedbackForm.open('no')}>tell us what you were looking for</button>.
        </p>
      )}
      {total === 0 && weaker > 0 && !after && (
        <p className="notice">
          No projects match well. Try different words or widen the filters,{' '}
          <button onClick={() => onWeaker(true)}>show the {weaker.toLocaleString('en-US')} weaker matches</button>, or{' '}
          <button onClick={() => feedbackForm.open('no')}>tell us what you were looking for</button>.
        </p>
      )}
      {filed && filed.all === 0 && filed.any > 0 && offset === 0 && (
        <p className="notice">No projects are filed under {filed.of === 2 ? 'both' : `all ${filed.of}`}.</p>
      )}
    </>
  )
}

// The heading over the result at i on the page, if it starts a part.
export function Part({ view, i }: { view: Shown; i: number }) {
  const heading = part(view, i)
  return (
    heading && (
      <h2 className="tier">
        {heading.label} <span>{heading.count.toLocaleString('en-US')}</span>
      </h2>
    )
  )
}

// The way to the weaker matches where the pages of likely ones end.
export function End({ view, onWeaker }: { view: Shown; onWeaker: (all: boolean) => void }) {
  const { total, weaker, after, pages, query } = view
  if (!(total > 0 && query.page >= pages && weaker > 0 && !after)) return null
  return (
    <p className="notice">
      <button onClick={() => onWeaker(true)}>{counted(weaker, 'weaker match', 'weaker matches')}</button>
    </p>
  )
}
