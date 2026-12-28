// The tracks as records: what the covers and a record's page show.
import { computed, signal } from '@preact/signals'
import type { Track } from './contracts'
import { shown, tracks } from './library'

export interface Record {
  /** The album's id; a single track is a record of its own, under minus its id. */
  id: number
  albumId: number | null
  title: string
  artist: string
  tracks: Track[]
}

export const recordOf = (t: Track) => t.album_id ?? -t.id

function group(list: Track[]): Record[] {
  const found = new Map<number, Record>()
  for (const t of list) {
    const id = recordOf(t)
    const record = found.get(id)
    if (record) record.tracks.push(t)
    else found.set(id, { id, albumId: t.album_id, title: t.album || t.title, artist: t.albumartist || t.artist, tracks: [t] })
  }
  return [...found.values()]
}

/** The records with a track in the focus, in the list's order. */
export const records = computed(() => group(shown.value))

export type Look = 'covers' | 'tracks'
const KEPT = 'segue.library'
export const look = signal<Look>(localStorage.getItem(KEPT) === 'covers' ? 'covers' : 'tracks')
export const lookAs = (next: Look) => {
  localStorage.setItem(KEPT, next)
  look.value = next
  opened.value = null
}

export const opened = signal<number | null>(null)

/** The open record with all its tracks, also those outside the focus. */
export const record = computed(() => {
  const id = opened.value
  if (id === null) return null
  const own = (tracks.value ?? []).filter((t) => recordOf(t) === id)
    .sort((a, b) => (a.disc ?? 0) - (b.disc ?? 0) || (a.track ?? 0) - (b.track ?? 0) || a.id - b.id)
  return group(own)[0] ?? null
})
