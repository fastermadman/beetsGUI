// What imports have done and what waits for an answer. The ledger (parked.py) is
// the one source; this only asks it.
import { signal } from '@preact/signals'
import { job } from './job'

export interface Counts {
  found: number
  imported: number
  parked: number
  skipped: number
  failed: number
}

export interface Line {
  id: string
  code: string
  values: Record<string, string | number>
}

export interface Latest {
  summary: { run: string; status: string; files: Counts; balanced: boolean }
  paths: string[]
  recent: Line[]
}

export interface Candidate {
  index: number
  similarity: number
  disambiguation: string
  artist: string
  title: string
  year: number | null
  country: string | null
  media: string | null
  label: string | null
  tracks: { current: string; new: string; current_artist: string; new_artist: string }[]
  extra_items?: string[]
  extra_tracks?: string[]
}

export interface Copy {
  artist: string
  name: string
  tracks: number
  format: string | null
  bitdepth?: number
  samplerate?: number
  bitrate?: number
  track_titles: string[] | null
}

export interface Parked extends Line {
  run: string
  state: 'parked' | 'failed'
  paths: string[]
  files: number
  choices: string[]
  answered: boolean
  question: {
    kind: 'album' | 'item' | 'duplicate'
    current?: { artist: string; album?: string; title?: string }
    candidates?: Candidate[]
    existing?: Copy[]
    new?: Copy
    recommendation?: string
  } | null
}

export const latest = signal<Latest | null>(null)
/** null until first asked. Failed records come after the waiting ones. */
export const items = signal<Parked[] | null>(null)
/** How many records wait, for the badge. */
export const waiting = signal(0)
export const trouble = signal<string | null>(null)

export async function ask<T>(url: string, body?: unknown): Promise<T> {
  const reply = await fetch(url, {
    cache: 'no-store',
    ...(body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  })
  const answer = await reply.json()
  if (!answer.ok && answer.error) throw new Error(answer.error)
  return answer as T
}

let known = ''

async function loadItems() {
  const reply = await ask<{ items: Parked[]; failed: Parked[] }>('/parked')
  items.value = [...reply.items, ...reply.failed]
}

/** The count is cheap, so the whole list is only fetched when it moved. */
export async function refresh(screen: boolean) {
  try {
    const counts = await ask<{ count: number; failed: number }>('/parked/count')
    waiting.value = counts.count + counts.failed
    if (screen) {
      latest.value = (await ask<{ latest: Latest | null }>('/import/latest')).latest
      const now = `${counts.count}/${counts.failed}/${latest.value?.summary.run}`
      if (now !== known || !items.value || items.value.some((i) => i.answered)) {
        await loadItems()
        known = now
      }
    }
    trouble.value = null
  } catch (error) {
    trouble.value = (error as Error).message
  }
}

job.subscribe(() => void refresh(false))

const EVERY = 1500 // milliseconds

/** Keeps a screen's numbers fresh while it is shown. Returns how to stop. */
export function watchImports(): () => void {
  void refresh(true)
  const timer = setInterval(() => {
    if (!document.hidden) void refresh(true)
  }, EVERY)
  return () => clearInterval(timer)
}
