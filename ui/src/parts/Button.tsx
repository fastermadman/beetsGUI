import type { ComponentChildren } from 'preact'
import { Keycap } from './Keycap'

interface Props {
  children: ComponentChildren
  /** `primary` is the one filled button of a group: what Enter does. */
  kind?: 'plain' | 'primary' | 'quiet'
  keycap?: string
  on?: boolean
  disabled?: boolean
  onClick?: () => void
}

export function Button({ children, kind = 'plain', keycap, on, disabled, onClick }: Props) {
  return (
    <button type="button" class={`button ${kind}${on ? ' on' : ''}`} aria-pressed={on} disabled={disabled} onClick={onClick}>
      {children}
      {keycap && <Keycap name={keycap} />}
    </button>
  )
}
