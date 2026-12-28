import type { ComponentChildren } from 'preact'
import { useDismiss } from './dismiss'

/** A small panel next to what opened it. Where it sits is the opener's CSS. */
export function Popover({ children, onClose }: { children: ComponentChildren; onClose?: () => void }) {
  useDismiss(onClose)
  return <div class="popover" role="dialog">{children}</div>
}
