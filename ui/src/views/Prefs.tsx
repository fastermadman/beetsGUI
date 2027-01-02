import { keyColours, keyName, notation, type Notation } from '../keys'
import { Button } from '../parts/Button'
import { t } from '../texts'
import { chosen, choose, type Choice } from '../theme'

const THEMES: Choice[] = ['system', 'dark', 'light']
const NOTATIONS: Notation[] = ['openkey', 'camelot']

export function Prefs() {
  return (
    <>
      <h1>{t('place.settings')}</h1>
      <h2>{t('prefs.theme')}</h2>
      <div class="row">
        {THEMES.map((theme) => (
          <Button key={theme} on={chosen.value === theme} onClick={() => choose(theme)}>{t(`prefs.theme.${theme}`)}</Button>
        ))}
      </div>
      <h2>{t('prefs.keys')}</h2>
      <div class="row">
        {NOTATIONS.map((as) => (
          <Button key={as} on={notation.value === as} onClick={() => (notation.value = as)}>
            {t(`prefs.keys.${as}`, { sample: keyName('8A', as) })}
          </Button>
        ))}
      </div>
      <div class="row">
        <Button on={keyColours.value} onClick={() => (keyColours.value = !keyColours.value)}>{t('library.colours')}</Button>
      </div>
      <p>{t('prefs.rest')}</p>
      <a href={`/old#do=${encodeURIComponent('openPrefs()')}`}>{t('place.old_open')}</a>
    </>
  )
}
