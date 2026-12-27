import type { ComponentChildren } from 'preact'
import { keyName, notation } from '../keys'
import { longer, t } from '../texts'
import { theme } from '../theme'
import { Button } from './Button'
import { Chip } from './Chip'
import { Energy } from './Energy'
import { Keycap } from './Keycap'
import { KeyLabel } from './KeyLabel'

const KEYS = Array.from({ length: 12 }, (_, i) => [`${i + 1}A`, `${i + 1}B`]).flat()

// data-part names the file in parts/, so test_parts.py can tell that none is missing.
function Part({ name, children }: { name: string; children: ComponentChildren }) {
  return (
    <section data-part={name}>
      <h2>{name}</h2>
      <div class="row">{children}</div>
    </section>
  )
}

export function PartsPage() {
  const nothing = () => {}
  // Columns run 1 to 12 in whichever notation is shown.
  const keys = [...KEYS].sort((a, b) => parseInt(keyName(a, notation.value), 10) - parseInt(keyName(b, notation.value), 10))
  return (
    <main>
      <h1>{t('parts.title')}</h1>
      <div class="row">
        <Button on={theme.value === 'light'} onClick={() => (theme.value = theme.value === 'light' ? 'dark' : 'light')}>
          {t('parts.light')}
        </Button>
        <Button on={longer.value} onClick={() => (longer.value = !longer.value)}>{t('parts.longer')}</Button>
        <Button on={notation.value === 'camelot'} onClick={() => (notation.value = notation.value === 'camelot' ? 'openkey' : 'camelot')}>
          {t('parts.camelot')}
        </Button>
      </div>
      <Part name="Button">
        <Button kind="primary" keycap="↵">{t('parts.sample.primary')}</Button>
        <Button>{t('parts.sample.plain')}</Button>
        <Button on>{t('parts.sample.on')}</Button>
        <Button kind="quiet">{t('parts.sample.quiet')}</Button>
        <Button disabled>{t('parts.sample.disabled')}</Button>
      </Part>
      <Part name="Chip">
        <Chip label={t('parts.sample.word')} onRemove={nothing} />
      </Part>
      <Part name="Keycap">
        <Keycap name="⌘K" />
        <Keycap name="E" />
      </Part>
      <Part name="Energy">
        <Energy level={4} />
        <Energy level={2} from="file" />
        <Energy level={null} />
      </Part>
      <Part name="KeyLabel">
        <KeyLabel code="8A" />
        <KeyLabel code={null} />
        {/* Relative keys share a number: minor (A) above its major (B). */}
        <div class="pairs">
          {keys.map((code) => <KeyLabel key={code} code={code} coloured />)}
        </div>
      </Part>
    </main>
  )
}
