import { YEARS } from '../project.ts'

// One end of the year range. An end left unset shows the year it stands
// for, the index's first or last, so the pair reads "1980 to 2026": the
// whole span, which filters nothing. There is no "Any year" in the list, as
// that year means the same; choosing it unsets the end again, so the address
// keeps no bound that filters nothing. An end that narrows the results is
// drawn as a chosen chip is, and the others as the discipline list's button,
// so a glance at the row shows what is filtered.
export function YearSelect({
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
