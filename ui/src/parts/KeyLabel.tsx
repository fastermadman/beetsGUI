import { t } from '../texts'

/** A Camelot key such as "8A". `coloured` is the key colours setting, off at first. */
export function KeyLabel({ code, coloured = false }: { code: string | null; coloured?: boolean }) {
  if (!code) return <span class="key none">{t('key.none')}</span>
  return <span class={coloured ? `key coloured key-${code.toLowerCase()}` : 'key'}>{code}</span>
}
