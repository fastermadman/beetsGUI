// Engine tests 4 and 6 (docs/design/build-plan.md): two decks to play with, and the
// figures that tell whether the sound card was ever kept waiting.
import { useEffect, useRef } from 'preact/hooks'
import type { EngineSound, Track } from '../contracts'
import { movingWaveform } from '../draw/moving'
import {
  connect, cue, DECKS, disconnect, engine, engineProblem, jump, loadOn, loop, match, nudge, placeNow, play,
  resize, sizes, tell, titles, waves, type DeckNumber,
} from '../engine'
import { keyColours } from '../keys'
import { current, load, search, shown, sort, sortBy, type Column } from '../library'
import { Button } from '../parts/Button'
import { Field } from '../parts/Field'
import { KeyLabel } from '../parts/KeyLabel'
import { Table, type TableColumn } from '../parts/Table'
import { formatDuration, t } from '../texts'

const NAMES = ['A', 'B'] as const
const KEYS = [
  { play: 'Q', cue: 'W', loop: 'E', back: 'A', on: 'S', slower: 'Z', faster: 'X' },
  { play: 'U', cue: 'I', loop: 'O', back: 'J', on: 'K', slower: 'N', faster: 'M' },
] as const

const beats = (size: number) => (size < 1 ? `1/${1 / size}` : String(size))
const percent = (tempo: number) => ((tempo - 1) * 100).toFixed(2)

function Wave({ deck }: { deck: DeckNumber }) {
  const ref = useRef<HTMLCanvasElement>(null)
  const wave = waves[deck].value
  useEffect(() => {
    if (!wave) return
    const draw = movingWaveform(ref.current!, wave)
    // Straight from the engine's last message, never through the state of the page.
    let next = requestAnimationFrame(function frame() {
      const now = engine.peek()?.decks[deck]
      if (now) draw(placeNow(now), now)
      next = requestAnimationFrame(frame)
    })
    return () => cancelAnimationFrame(next)
  }, [wave])
  return <canvas ref={ref} class="drawing-wave" data-deck={NAMES[deck]} />
}

function Deck({ deck }: { deck: DeckNumber }) {
  const now = engine.value?.decks[deck]
  const keys = KEYS[deck]
  const off = !now?.length
  const size = t('decks.beats', { count: sizes[deck].value, beats: beats(sizes[deck].value) })
  return (
    <section class="deck" aria-label={t('decks.deck', { name: NAMES[deck] })}>
      <div class="row">
        <h2>{NAMES[deck]}</h2>
        <strong>{titles[deck].value || t('decks.empty')}</strong>
        {now?.loading && <span>{t('decks.loading')}</span>}
        {now?.failed && <span role="alert">{t('decks.failed', { why: now.failed })}</span>}
        {now && !off && (
          <span class="count">
            {t('decks.where', {
              at: formatDuration(Math.max(0, now.at)), length: formatDuration(now.length),
              bpm: now.bpm ? (now.bpm * now.tempo).toFixed(2) : '?',
            })}
          </span>
        )}
      </div>
      <Wave deck={deck} />
      <div class="row">
        <Button kind="primary" keycap={keys.play} on={now?.playing} disabled={off} onClick={() => play(deck)}>{t('decks.play')}</Button>
        <Button keycap={keys.cue} disabled={off} onClick={() => cue(deck)}>{t('decks.cue')}</Button>
        <Button keycap={keys.loop} on={now?.loop_from != null} disabled={off} onClick={() => loop(deck)}>{t('decks.loop', { size })}</Button>
        <Button disabled={off} onClick={() => resize(deck, 0.5)}>{t('decks.half')}</Button>
        <Button disabled={off} onClick={() => resize(deck, 2)}>{t('decks.double')}</Button>
        <Button keycap={keys.back} disabled={off} onClick={() => jump(deck, -1)}>{t('decks.jump_back')}</Button>
        <Button keycap={keys.on} disabled={off} onClick={() => jump(deck, 1)}>{t('decks.jump_on')}</Button>
        <Button keycap={keys.slower} disabled={off} onClick={() => nudge(deck, -1)}>{t('decks.nudge_back')}</Button>
        <Button keycap={keys.faster} disabled={off} onClick={() => nudge(deck, 1)}>{t('decks.nudge_on')}</Button>
        <Field type="number" label={t('decks.tempo')} value={percent(now?.tempo ?? 1)} settled
          onValue={(v) => tell({ do: 'tempo', deck, tempo: 1 + (Number(v) || 0) / 100 })} />
        <Button disabled={off} onClick={() => tell({ do: 'tempo', deck, tempo: 1 })}>{t('decks.zero')}</Button>
        <Button disabled={off} onClick={() => match(deck)}>{t('decks.match')}</Button>
      </div>
    </section>
  )
}

function Figures({ sound }: { sound: EngineSound }) {
  return (
    <p class="strip" data-figures>
      {t('decks.figures', {
        time: formatDuration(sound.seconds), dropouts: sound.dropouts, slowest: sound.slowest.toFixed(2),
        limit: ((sound.buffer / sound.rate) * 500).toFixed(1), ready: sound.ready,
        ready_slowest: sound.ready_slowest.toFixed(1), late: sound.late, missing: sound.missing,
      })}
    </p>
  )
}

const columns = (): TableColumn<Track, Column>[] => [
  { id: 'title', title: t('library.title_col'), cell: (r) => r.title },
  { id: 'artist', title: t('library.artist_col'), cell: (r) => r.artist },
  { id: 'key', title: t('library.key_col'), cell: (r) => <KeyLabel code={r.camelot} coloured={keyColours.value} /> },
  { id: 'bpm', title: t('library.tempo_col'), figure: true, cell: (r) => r.bpm || <KeyLabel code={null} /> },
  { id: 'length', title: t('library.time_col'), figure: true, cell: (r) => formatDuration(r.length) },
]

function put(deck: DeckNumber, id: number | null) {
  const track = shown.value.find((r) => r.id === id)
  if (track) void loadOn(deck, track.id, `${track.artist} - ${track.title}`)
}

function List() {
  // A double click takes the deck that stands still.
  const free = (): DeckNumber => (engine.value?.decks[0]?.playing ? 1 : 0)
  return (
    <>
      <div class="bar">
        <Field type="search" label={t('library.search')} value={search.value} onValue={(v) => (search.value = v)} />
        {DECKS.map((deck) => (
          <Button key={deck} disabled={current.value === null} onClick={() => put(deck, current.value)}>
            {t('decks.load', { name: NAMES[deck] })}
          </Button>
        ))}
      </div>
      <Table label={t('library.list')} columns={columns()} rows={shown.value} rowId={(r) => r.id} current={current.value}
        sort={sort.value} onSort={sortBy} onPick={(id) => (current.value = id)} onOpen={(id) => put(free(), id)} />
    </>
  )
}

export function Decks() {
  useEffect(() => {
    void load()
    void connect()
    return disconnect
  }, [])
  const now = engine.value
  return (
    <div class="library">
      <header class="bar">
        <h1>{t('decks.title')}</h1>
        {now && (
          <>
            <Button on={now.key_lock} onClick={() => tell({ do: 'key_lock', on: !now.key_lock })}>{t('decks.key_lock')}</Button>
            <Button on={now.snap} onClick={() => tell({ do: 'snap', on: !now.snap })}>{t('decks.snap')}</Button>
            <Button on={now.through} onClick={() => tell({ do: 'through', on: !now.through })}>{t('decks.through')}</Button>
            <Button onClick={() => tell({ do: 'clear' })}>{t('decks.clear')}</Button>
            <span class="count">{t('decks.sound', { device: now.sound.device, rate: now.sound.rate, buffer: now.sound.buffer })}</span>
          </>
        )}
      </header>
      {engineProblem.value && (
        <div class="strip row" role="alert">
          {engineProblem.value} <Button onClick={() => void connect()}>{t('engine.again')}</Button>
        </div>
      )}
      {DECKS.map((deck) => <Deck key={deck} deck={deck} />)}
      {now && <Figures sound={now.sound} />}
      <List />
    </div>
  )
}
