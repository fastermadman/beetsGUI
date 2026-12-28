import type { ComponentChildren } from 'preact'
import { useDismiss } from './dismiss'

interface Props {
  title: string
  children: ComponentChildren
  /** Buttons, the filled one first. */
  actions: ComponentChildren
  onClose?: () => void
}

/** Rises from the foot, with a before and after. It does not block the page. */
export function Sheet({ title, children, actions, onClose }: Props) {
  useDismiss(onClose)
  return (
    <section class="sheet" role="dialog" aria-label={title}>
      <h2>{title}</h2>
      {children}
      <div class="row">{actions}</div>
    </section>
  )
}
