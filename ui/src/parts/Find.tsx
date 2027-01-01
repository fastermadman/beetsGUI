import { useEffect, useRef, useState } from 'preact/hooks'
import { t } from '../texts'
import { Keycap } from './Keycap'
import { useDismiss } from './dismiss'

export interface Found {
  id: string
  label: string
  keycap?: string
  /** What it is matched on, when more than the label. */
  words?: string
  /** Offered only once something is typed. */
  typed?: boolean
  run: () => void
}

// A library holds thousands; type more to narrow.
const MOST = 30

/** Type, arrow, Enter. Escape or a click outside closes it. */
export function Find({ items, onClose }: { items: Found[]; onClose: () => void }) {
  const [query, setQuery] = useState('')
  const [at, setAt] = useState(0)
  const input = useRef<HTMLInputElement>(null)
  useDismiss(onClose)
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    input.current?.focus({ preventScroll: true })
    return () => before?.focus()
  }, [])
  const asked = query.toLocaleLowerCase().split(/\s+/).filter(Boolean)
  const hits = items.filter((item) => {
    const words = (item.words ?? item.label).toLocaleLowerCase()
    return (!item.typed || asked.length > 0) && asked.every((word) => words.includes(word))
  }).slice(0, MOST)
  const chosen = Math.min(at, hits.length - 1)
  const pick = (item: Found | undefined) => {
    if (!item) return
    onClose()
    item.run()
  }
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter') pick(hits[chosen])
    else if (event.key === 'ArrowDown') setAt((chosen + 1) % Math.max(hits.length, 1))
    else if (event.key === 'ArrowUp') setAt((chosen - 1 + hits.length) % Math.max(hits.length, 1))
    else return
    event.preventDefault()
  }
  return (
    <div class="find" role="dialog" aria-label={t('find.title')} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div class="find-box">
        <input ref={input} value={query} placeholder={t('find.hint')} aria-label={t('find.hint')} spellcheck={false}
          onInput={(e) => { setQuery(e.currentTarget.value); setAt(0) }} onKeyDown={onKeyDown} />
        <ul>
          {hits.map((item, i) => (
            <li key={item.id}>
              <button type="button" class={i === chosen ? 'on' : ''} aria-current={i === chosen} onClick={() => pick(item)}>
                {item.label}
                {item.keycap && <Keycap name={item.keycap} />}
              </button>
            </li>
          ))}
          {!hits.length && <li class="none">{t('find.none')}</li>}
        </ul>
      </div>
    </div>
  )
}
