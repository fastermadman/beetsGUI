// The Library's data and what you have narrowed it to. The beets query goes to the
// server (the one scope path); key and tempo are exact values on rows the page
// already holds, so the wheel answers at once.
import { computed, effect, signal } from '@preact/signals'
import type { Track } from './contracts'
import { job } from './job'
import { say } from './message'
import { t } from './texts'
import { where } from './router'

export const tracks = signal<Track[] | null>(null)
export const problem = signal<string | null>(null)

export const search = signal('')
export const raw = signal('')
export const keys = signal<ReadonlySet<string>>(new Set())
export const NO_KEY = 'none'
export const tempo = signal<{ from: number | null; to: number | null }>({ from: null, to: null })
/** The ids the queries match; null when there is no query. */
const matched = signal<ReadonlySet<number> | null>(null)
export const queryProblem = signal<string | null>(null)

export type Column = 'title' | 'artist' | 'album' | 'key' | 'bpm' | 'length' | 'energy' | 'format'
export const sort = signal<{ by: Column; down: boolean }>({ by: 'artist', down: false })
export const current = signal<number | null>(null)
export const focusOpen = signal(false)
export const closeFocus = () => void (focusOpen.value = false)
export const searchBox: { current: HTMLInputElement | null } = { current: null }
export const focusSearch = () => searchBox.current?.focus()

/** Runs a key's action on the Library; false leaves the key to the browser. */
export function onLibrary(run: () => unknown): boolean {
  if (where.value.path !== '/library') return false
  run()
  return true
}

async function ask<T>(url: string, signal?: AbortSignal): Promise<T> {
  const reply = await fetch(url, { cache: 'no-store', signal })
  const body = await reply.json()
  if (!body.ok) throw new Error(body.error ?? reply.statusText)
  return body as T
}

export async function load() {
  try {
    tracks.value = (await ask<{ tracks: Track[] }>('/library/rows')).tracks
    problem.value = null
  } catch (error) {
    problem.value = (error as Error).message
  }
}

// Tracks may have come or gone once a job is over.
let wasRunning = false
let version = signal(0)
job.subscribe((now) => {
  if (wasRunning && !now) {
    void load()
    version.value++
  }
  wasRunning = !!now
})

effect(() => {
  const queries = [search.value, raw.value].filter((q) => q.trim())
  void version.value
  queryProblem.value = null
  if (!queries.length) {
    matched.value = null
    return
  }
  const stop = new AbortController()
  // A short wait, so typing a word asks beets once.
  const timer = setTimeout(async () => {
    try {
      const url = `/library/focus?${new URLSearchParams(queries.map((q) => ['q', q]))}`
      matched.value = new Set((await ask<{ ids: number[] }>(url, stop.signal)).ids)
    } catch (error) {
      if (!stop.signal.aborted) queryProblem.value = (error as Error).message
    }
  }, 150)
  return () => {
    clearTimeout(timer)
    stop.abort()
  }
})

/** Everything but the keys, so the wheel can follow the rest of the focus. */
const beforeKeys = computed(() => {
  const ids = matched.value
  const { from, to } = tempo.value
  return (tracks.value ?? []).filter((track) =>
    (!ids || ids.has(track.id)) &&
    (from === null || (track.bpm > 0 && track.bpm >= from)) &&
    (to === null || (track.bpm > 0 && track.bpm <= to)))
})

export const keyCounts = computed(() => {
  const counts = new Map<string, number>()
  for (const track of beforeKeys.value) {
    const key = track.camelot ?? NO_KEY
    counts.set(key, (counts.get(key) ?? 0) + 1)
  }
  return counts
})

const words = new Intl.Collator(undefined, { sensitivity: 'base', numeric: true })
const wheelOrder = (code: string) => parseInt(code, 10) * 2 + (code.endsWith('B') ? 1 : 0)

/** Unknown values come last in both directions. */
function compare(a: Track, b: Track, by: Column, down: boolean): number {
  const value = (t: Track) =>
    by === 'key' ? (t.camelot ? wheelOrder(t.camelot) : null)
      : by === 'bpm' ? t.bpm || null
        : by === 'length' ? t.length
          : t[by] || null
  const x = value(a)
  const y = value(b)
  if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1
  const order = typeof x === 'number' ? x - (y as number) : words.compare(x, y as string)
  return down ? -order : order
}

export const shown = computed(() => {
  const chosen = keys.value
  const list = beforeKeys.value.filter((t) => !chosen.size || chosen.has(t.camelot ?? NO_KEY))
  const { by, down } = sort.value
  return list.sort((a, b) =>
    compare(a, b, by, down) || words.compare(a.artist, b.artist) || words.compare(a.album, b.album) ||
    (a.disc ?? 0) - (b.disc ?? 0) || (a.track ?? 0) - (b.track ?? 0) || a.id - b.id)
})

export const sortBy = (by: Column) => void (sort.value = { by, down: sort.value.by === by && !sort.value.down })

export function toggleKey(key: string) {
  const next = new Set(keys.value)
  if (!next.delete(key)) next.add(key)
  keys.value = next
}

export function clearFocus() {
  search.value = ''
  raw.value = ''
  keys.value = new Set()
  tempo.value = { from: null, to: null }
}

export function move(by: number, list = shown.value) {
  if (!list.length) return
  const at = list.findIndex((t) => t.id === current.value)
  const next = at < 0 ? 0 : Math.max(0, Math.min(list.length - 1, at + by))
  current.value = list[next]!.id
}

async function send(url: string, body: object): Promise<{ change: number | null }> {
  const reply = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const got = await reply.json()
  if (!got.ok) throw new Error(got.error ?? reply.statusText)
  return got
}

/** Your energy on the chosen track, 1 to 5; null takes it away. */
export async function markEnergy(level: number | null) {
  const track = tracks.value?.find((one) => one.id === current.value)
  if (!track) return
  try {
    const { change } = await send('/facts/energy', { scope: { ids: [track.id] }, value: level })
    await load()
    if (change === null) return
    const text = level === null ? t('energy.cleared', { title: track.title }) : t('energy.marked', { level, title: track.title })
    say(text, () => void send('/facts/undo', { change }).then(load, (error: Error) => say(error.message)))
  } catch (error) {
    say((error as Error).message)
  }
}
