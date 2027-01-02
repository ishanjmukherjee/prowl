import { FIRST_YEAR, LAST_YEAR, YEARS } from '../project.ts'

// The year filter: the first and the last year of a range.
export function Years({ from, to, onChange }: { from: string; to: string; onChange: (edit: { from?: string; to?: string }) => void }) {
  return (
    <div className="years" role="group" aria-label="Years">
      <YearSelect value={from} onChange={(from) => onChange({ from })} label="From year" unset={FIRST_YEAR} />
      <span>to</span>
      <YearSelect value={to} onChange={(to) => onChange({ to })} label="To year" unset={LAST_YEAR} />
    </div>
  )
}

// One end of the year range. An end left unset shows the year it stands
// for, the index's first or last, so the pair reads "1980 to 2026": the
// whole span, which filters nothing. There is no "Any year" in the list, as
// that year means the same; choosing it unsets the end again, so the address
// keeps no bound that filters nothing. An end that narrows the results is
// drawn as a chosen chip is, and the others as the discipline list's button,
// so a glance at the row shows what is filtered.
function YearSelect({
  value,
  onChange,
  label,
  unset,
}: {
  value: string
  onChange: (value: string) => void
  label: string
  unset: number
}) {
  const narrows = value !== '' && value !== String(unset)
  return (
    <span className={narrows ? 'select on' : 'select'}>
      <select
        value={value || unset}
        onChange={(e) => onChange(e.target.value === String(unset) ? '' : e.target.value)}
        aria-label={label}
      >
        {YEARS.map((y) => (
          <option key={y} value={y}>
            {y}
          </option>
        ))}
      </select>
    </span>
  )
}
