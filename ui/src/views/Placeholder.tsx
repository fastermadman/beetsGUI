import { t } from '../texts'
import type { Where } from '../router'

const TABS = [['shape', '⌘1'], ['explore', '⌘2'], ['timeline', '⌘3'], ['play', '⌘4']] as const

/** A place that has its address but not yet its screen. */
export function Placeholder({ at }: { at: Where }) {
  return (
    <>
      {at.id !== undefined && (
        <div class="row">
          {TABS.map(([view, key]) => (
            <a key={view} href={`#/set/${at.id}/${view}`} aria-current={at.route?.path.endsWith(view) ? 'page' : undefined}>
              {t(`place.${view}`)} <kbd class="keycap">{key}</kbd>
            </a>
          ))}
        </div>
      )}
      <h1>{t(at.route ? at.route.title : 'place.unknown')}</h1>
      <p>{t(at.route ? 'place.not_built' : 'place.unknown_help')}</p>
      {at.route ? <a href="/old">{t('place.old_open')}</a> : <a href="#/library">{t('place.library')}</a>}
    </>
  )
}
