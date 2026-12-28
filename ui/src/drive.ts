// The music drive is missing (#181). /status says so, and is asked on start and
// while the window is in sight, so pulling the drive shows up on any screen.
import { signal } from '@preact/signals'
import { load } from './library'

const EVERY = 5000 // milliseconds

/** The path that could not be found; null while the drive is there. */
export const missingPath = signal<string | null>(null)

export async function checkDrive() {
  try {
    const reply = await fetch('/status', { cache: 'no-store', signal: AbortSignal.timeout(4000) })
    const { library_unavailable: missing } = await reply.json()
    const back = missingPath.value !== null && !missing
    missingPath.value = missing ? missing.values.path : null
    if (back) void load()
  } catch {
    // Server away or slow: keep what we knew.
  }
}

export function watchDrive() {
  const look = () => {
    if (!document.hidden) void checkDrive()
  }
  look()
  const timer = window.setInterval(look, EVERY)
  document.addEventListener('visibilitychange', look)
  return () => {
    clearInterval(timer)
    document.removeEventListener('visibilitychange', look)
  }
}
