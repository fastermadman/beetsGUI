import { t } from '../texts'

export type Level = 1 | 2 | 3 | 4 | 5 | null

interface Props {
  /** 1 to 5, or null when nobody has said. Segue never fills in a number. */
  level: Level
  /** White (black in light) is what you decided, grey is read from the file. */
  from?: 'yours' | 'file'
}

export function Energy({ level, from = 'yours' }: Props) {
  if (level === null) {
    return <span class="energy none" role="img" aria-label={t('energy.none')}>–</span>
  }
  return (
    <span class={`energy ${from}`} role="img" aria-label={t('energy.level', { level })}>
      {[1, 2, 3, 4, 5].map((n) => <i key={n} class={n <= level ? 'on' : ''} />)}
    </span>
  )
}
