// The page's end of the sound engine (engine/decks). It says what to do, and is told
// where the decks are; in between, `placeNow` works the place out.
import { signal } from '@preact/signals'
import type { EngineCommand, EngineDeck, EngineState } from './contracts'
import { readWaveform, type Waveform } from './draw/waveform'
import { shown } from './library'
import { where } from './router'
import { lookup, t } from './texts'

export const DECKS = [0, 1] as const
export type DeckNumber = (typeof DECKS)[number]

export const engine = signal<EngineState | null>(null)
export const engineProblem = signal<string | null>(null)
export const waves = [signal<Waveform | null>(null), signal<Waveform | null>(null)] as const
/** What each deck was asked to play, for its title. */
export const titles = [signal(''), signal('')] as const
/** Beats in the next loop or jump. */
export const sizes = [signal(4), signal(4)] as const

const SMALLEST = 1 / 8
const LARGEST = 128
const NUDGE = 5 // ms

let socket: WebSocket | null = null
let told = 0 // when the last state came

export async function connect() {
  engineProblem.value = null
  try {
    const reply = await (await fetch('/engine/start', { method: 'POST' })).json()
    if (!reply.ok) throw new Error(lookup(reply.code ?? 'engine.gone'))
    const opened = new WebSocket(`ws://127.0.0.1:${reply.port}/${reply.secret}`)
    socket = opened
    opened.binaryType = 'arraybuffer'
    opened.onmessage = ({ data }) => {
      if (socket !== opened) return
      if (typeof data === 'string') {
        told = performance.now()
        engine.value = JSON.parse(data)
      } else {
        const deck = new DataView(data).getUint8(0)
        waves[deck === 0 ? 0 : 1].value = readWaveform(data.slice(1))
      }
    }
    opened.onclose = () => {
      if (socket !== opened) return
      engine.value = null
      engineProblem.value = t('engine.gone')
    }
  } catch (error) {
    engineProblem.value = (error as Error).message
  }
}

export function disconnect() {
  const old = socket
  socket = null
  old?.close()
  engine.value = null
}

export const tell = (command: EngineCommand) => {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(command))
}

/** Seconds into the track that is heard now. */
export function placeNow(deck: EngineDeck): number {
  return deck.playing ? deck.at + ((performance.now() - told) / 1000) * deck.tempo : deck.at
}

export async function loadOn(deck: DeckNumber, id: number, title: string) {
  const reply = await (await fetch(`/engine/track/${id}`)).json()
  if (!reply.ok) return void (engineProblem.value = reply.error)
  titles[deck].value = title
  waves[deck].value = null
  tell({ do: 'load', deck, path: reply.path, bpm: reply.bpm })
}

/** Loads a track from the list on screen. */
export function put(deck: DeckNumber, id: number | null) {
  const track = shown.value.find((r) => r.id === id)
  if (track) void loadOn(deck, track.id, `${track.artist} - ${track.title}`)
}

const looping = (deck: DeckNumber) => engine.value?.decks[deck]?.loop_from != null

export const play = (deck: DeckNumber) => tell({ do: 'play', deck })
export const cue = (deck: DeckNumber) => tell({ do: 'cue', deck })
export const loop = (deck: DeckNumber) => tell({ do: 'loop', deck, beats: looping(deck) ? 0 : sizes[deck].value })
export const jump = (deck: DeckNumber, way: 1 | -1) => tell({ do: 'jump', deck, beats: way * sizes[deck].value })
export const nudge = (deck: DeckNumber, way: 1 | -1) => tell({ do: 'nudge', deck, ms: way * NUDGE })

export function resize(deck: DeckNumber, by: 2 | 0.5) {
  sizes[deck].value = Math.min(LARGEST, Math.max(SMALLEST, sizes[deck].value * by))
  if (looping(deck)) tell({ do: 'loop', deck, beats: sizes[deck].value })
}

/** The same beats a minute as the other deck. */
export function match(deck: DeckNumber) {
  const [own, other] = [engine.value?.decks[deck], engine.value?.decks[deck === 0 ? 1 : 0]]
  if (own?.bpm && other?.bpm) tell({ do: 'tempo', deck, tempo: (other.bpm * other.tempo) / own.bpm })
}

/** Runs a key's action on the decks; false leaves the key to the browser. */
export function onDecks(run: () => void): boolean {
  if (where.value.path !== '/decks') return false
  run()
  return true
}
