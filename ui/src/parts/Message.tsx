import { t } from '../texts'
import { Keycap } from './Keycap'

/** Says what happened, at the top. Undo is offered here, not asked for beforehand. */
export function Message({ text, onUndo }: { text: string; onUndo?: () => void }) {
  return (
    <div class="message" role="status">
      <span>{text}</span>
      {onUndo && (
        <button type="button" onClick={onUndo}>
          {t('message.undo')}
          <Keycap name="⌘Z" />
        </button>
      )}
    </div>
  )
}
