import type { Ref } from 'preact'
import { Keycap } from './Keycap'

interface Props {
  label: string
  value: string
  type?: 'text' | 'search' | 'number'
  keycap?: string
  inputRef?: Ref<HTMLInputElement>
  /** Every keystroke, or with `onEnter` only when Enter or leaving settles it. */
  onValue: (value: string) => void
  settled?: boolean
}

export function Field({ label, value, type = 'text', keycap, inputRef, onValue, settled }: Props) {
  const give = (e: Event) => onValue((e.target as HTMLInputElement).value)
  return (
    <label class="field">
      <span>{label}</span>
      <input
        ref={inputRef} type={type as 'text'} value={value} spellcheck={false} list={undefined}
        onInput={settled ? undefined : give} onChange={settled ? give : undefined}
      />
      {keycap && <Keycap name={keycap} />}
    </label>
  )
}
