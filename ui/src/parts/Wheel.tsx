// The key wheel: one hue per Camelot number (when colours are on), moll inside,
// dur outside, and how many tracks each key has.
import { keyColours, keyName, notation } from '../keys'
import { t } from '../texts'

const MIDDLE = 150
const RINGS = { A: [52, 94], B: [96, 146] } as const

function segment(number: number, [inner, outer]: readonly [number, number]) {
  // 12 sits at the top, as on a clock.
  const from = ((number % 12) * 30 - 105) * (Math.PI / 180)
  const to = from + 30 * (Math.PI / 180)
  const at = (r: number, a: number) => `${MIDDLE + r * Math.cos(a)} ${MIDDLE + r * Math.sin(a)}`
  return `M${at(outer, from)}A${outer} ${outer} 0 0 1 ${at(outer, to)}L${at(inner, to)}A${inner} ${inner} 0 0 0 ${at(inner, from)}Z`
}

interface Props {
  counts: ReadonlyMap<string, number>
  chosen: ReadonlySet<string>
  /** The key that stands for tracks with none. */
  none: string
  onToggle: (key: string) => void
}

export function Wheel({ counts, chosen, none, onToggle }: Props) {
  const press = (key: string, label: string) => ({
    role: 'button' as const, tabIndex: 0, 'aria-pressed': chosen.has(key),
    'aria-label': t('library.wheel_key', { key: label, count: counts.get(key) ?? 0 }),
    onClick: () => onToggle(key),
    onKeyDown: (e: KeyboardEvent) => {
      if (e.key !== 'Enter' && e.key !== ' ') return
      e.preventDefault()
      onToggle(key)
    },
  })
  return (
    <svg class={keyColours.value ? 'wheel coloured' : 'wheel'} viewBox="0 0 300 300">
      {(['A', 'B'] as const).flatMap((mode) => Array.from({ length: 12 }, (_, i) => {
        const code = `${i + 1}${mode}`
        const label = keyName(code, notation.value)
        const [inner, outer] = RINGS[mode]
        const angle = (((i + 1) % 12) * 30 - 90) * (Math.PI / 180)
        const x = MIDDLE + ((inner + outer) / 2) * Math.cos(angle)
        const y = MIDDLE + ((inner + outer) / 2) * Math.sin(angle)
        return (
          <g key={code} data-key={code} class={`segment key-${code.toLowerCase()}${counts.get(code) ? '' : ' empty'}`} {...press(code, label)}>
            <path d={segment(i + 1, RINGS[mode])} />
            <text x={x} y={y - 2}>{label}</text>
            <text class="count" x={x} y={y + 10}>{counts.get(code) ?? 0}</text>
          </g>
        )
      }))}
      <g data-key={none} class="segment middle" {...press(none, t('library.no_key'))}>
        <circle cx={MIDDLE} cy={MIDDLE} r={48} />
        <text class="total" x={MIDDLE} y={MIDDLE}>{counts.get(none) ?? 0}</text>
        <text class="count" x={MIDDLE} y={MIDDLE + 16}>{t('library.no_key')}</text>
      </g>
    </svg>
  )
}
