// What is open, newest last. Escape (actions.ts) closes the newest one first.
import { useLayoutEffect, useRef } from 'preact/hooks'

const open: (() => void)[] = []

export function useDismiss(onClose: (() => void) | undefined) {
  const close = useRef(onClose)
  close.current = onClose
  // Listed as soon as it is on screen, so an early Esc is not lost.
  useLayoutEffect(() => {
    if (!close.current) return
    const mine = () => close.current?.()
    open.push(mine)
    return () => void open.splice(open.indexOf(mine), 1)
  }, [])
}

export function dismissNewest(): boolean {
  const newest = open.at(-1)
  newest?.()
  return !!newest
}
