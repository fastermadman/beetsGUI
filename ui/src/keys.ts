// How a key is written. Data keeps the Camelot code ('8A'); only the label
// changes, so colours, sorting and harmonic rules do not depend on the setting.
import { signal } from '@preact/signals'

export type Notation = 'openkey' | 'camelot'

/** Open Key, as Traktor writes it (1m, 1d), unless the user chooses Camelot. */
export const notation = signal<Notation>('openkey')

/** '8A' -> '1m' in Open Key: A is moll, B is dur, and the numbers are 5 apart. */
export function keyName(camelot: string, as: Notation): string {
  if (as === 'camelot') return camelot
  const number = ((parseInt(camelot, 10) + 4) % 12) + 1
  return `${number}${camelot.endsWith('A') ? 'm' : 'd'}`
}
