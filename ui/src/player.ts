// The one player. It lives in the shell, so the music goes on while you move
// around. The <audio> element is the Player part; this is what it plays.
import { signal } from '@preact/signals'
import type { Track } from './contracts'
import { readWaveform, type Waveform } from './draw/waveform'
import { current, shown } from './library'
import { t } from './texts'

export const playing = signal<Track | null>(null)
export const wave = signal<Waveform | null>(null)
export const playProblem = signal<string | null>(null)
/** What came after it where it was started; it follows on from there. */
let queue: Track[] = []
export const audio: { current: HTMLAudioElement | null } = { current: null }

/** The element is new on the first play, so it is started here and by itself (autoPlay). */
export function play(id: number, list: Track[] = shown.value) {
  const track = list.find((t) => t.id === id)
  if (!track) return
  queue = [...list]
  current.value = id
  playProblem.value = null
  const same = playing.value?.id === id
  playing.value = track
  if (!same) void draw(track)
  if (same && audio.current) {
    audio.current.currentTime = 0
    void audio.current.play().catch(() => {})
  }
}

/** Space: pause and go on; with nothing loaded, the row you are on. */
export function toggle() {
  const element = audio.current
  if (element && playing.value) {
    if (element.paused) void element.play().catch(() => {})
    else element.pause()
  } else if (current.value !== null) play(current.value)
}

export function playNext() {
  const at = queue.findIndex((t) => t.id === playing.value?.id)
  const next = at < 0 ? undefined : queue[at + 1]
  if (next) play(next.id, queue)
}

/** The server makes it now if the background has not got there. Without one the line is dashed. */
async function draw(track: Track) {
  wave.value = null
  try {
    const reply = await fetch(`/waveform/${track.id}`)
    const read = reply.ok ? readWaveform(await reply.arrayBuffer()) : null
    if (playing.value === track) wave.value = read
  } catch {
    // No drawing; the music plays all the same.
  }
}

/** <audio> only says that it failed; the server says why. */
export async function explain() {
  const track = playing.value
  if (!track) return
  let why = t('player.cannot_decode', { format: track.format })
  try {
    const reply = await fetch(`/stream/${track.id}`, { headers: { Range: 'bytes=0-0' } })
    if (!reply.ok) why = (await reply.json()).error ?? why
  } catch {
    // Keep the general reason.
  }
  if (playing.value === track) playProblem.value = why
}
