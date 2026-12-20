import { useId } from 'react'

// One question of the form as a row of buttons, of which one may be chosen;
// a second click on the chosen one takes the answer back, since none is owed.
export function Question<T extends string>({
  legend,
  options,
  value,
  onChange,
}: {
  legend: string
  options: readonly (readonly [T, string])[]
  value: T | null
  onChange: (value: T | null) => void
}) {
  const name = useId()
  return (
    <fieldset>
      <legend>{legend}</legend>
      <div className="choices">
        {options.map(([v, label]) => (
          <label key={v} className="choice">
            <input
              type="radio"
              name={name}
              checked={value === v}
              onChange={() => onChange(v)}
              onClick={() => value === v && onChange(null)}
            />
            <span>{label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}

// What stands beside Send: how the answers given so far are kept.
export function Saved({ cue }: { cue: 'none' | 'saving' | 'saved' | 'unsaved' }) {
  return (
    <p className="note" role="status">
      {cue === 'saving' ? 'Saving…' : cue === 'saved' ? 'Saved' : cue === 'unsaved' ? 'Not saved yet.' : ''}
    </p>
  )
}
