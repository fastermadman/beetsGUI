import { signal } from '@preact/signals'

export interface Said {
  text: string
  undo?: () => void
}

const LASTS = 4200 // milliseconds
export const said = signal<Said | null>(null)
let timer = 0

export function say(text: string, undo?: () => void) {
  clearTimeout(timer)
  said.value = { text, undo }
  timer = window.setTimeout(() => (said.value = null), LASTS)
}

/** Takes back what the message on screen offers to. */
export function undo(): boolean {
  const last = said.value?.undo
  if (!last) return false
  said.value = null
  last()
  return true
}
