import { t } from '../texts'

/** Something chosen that can be taken away again. */
export function Chip({ label, onRemove }: { label: string; onRemove: () => void }) {
  return (
    <span class="chip">
      {label}
      <button type="button" aria-label={t('chip.remove', { label })} onClick={onRemove}>×</button>
    </span>
  )
}
