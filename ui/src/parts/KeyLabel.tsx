import { keyName, notation } from '../keys'
import { t } from '../texts'

/** Takes the Camelot code, such as "8A", and writes it in the chosen notation.
 *  `coloured` is the key colours setting, off at first. */
export function KeyLabel({ code, coloured = false }: { code: string | null; coloured?: boolean }) {
  if (!code) return <span class="key none">{t('key.none')}</span>
  return <span class={coloured ? `key coloured key-${code.toLowerCase()}` : 'key'}>{keyName(code, notation.value)}</span>
}
