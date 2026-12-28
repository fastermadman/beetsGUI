import { t } from '../texts'
import { Button } from './Button'

/** Something is wrong and stays wrong until it is fixed. Stays on every screen. */
export function Banner({ title, detail, onRetry }: { title: string; detail: string; onRetry: () => void }) {
  return (
    <div class="banner" role="alert">
      <div>
        <strong>{title}</strong>
        <small>{detail}</small>
      </div>
      <Button onClick={onRetry}>{t('banner.retry')}</Button>
    </div>
  )
}
