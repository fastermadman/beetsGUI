// How a key is written. Data keeps the Camelot code ('8A'); only the label
// changes, so colours, sorting and harmonic rules do not depend on the setting.
import { effect, signal } from '@preact/signals'

export type Notation = 'openkey' | 'camelot'

/** Open Key, as Traktor writes it (1m, 1d), unless the user chooses Camelot. */
export const notation = signal<Notation>(localStorage.getItem('segue.keys') === 'camelot' ? 'camelot' : 'openkey')
/** One hue per Camelot number on labels and the wheel. Off at first. */
export const keyColours = signal(localStorage.getItem('segue.keycolours') === 'on')

effect(() => {
  localStorage.setItem('segue.keys', notation.value)
  localStorage.setItem('segue.keycolours', keyColours.value ? 'on' : 'off')
})

export const CAMELOT = Array.from({ length: 12 }, (_, i) => [`${i + 1}A`, `${i + 1}B`]).flat()

/** '8A' -> '1m' in Open Key: A is moll, B is dur, and the numbers are 5 apart. */
export function keyName(camelot: string, as: Notation): string {
  if (as === 'camelot') return camelot
  const number = ((parseInt(camelot, 10) + 4) % 12) + 1
  return `${number}${camelot.endsWith('A') ? 'm' : 'd'}`
}
