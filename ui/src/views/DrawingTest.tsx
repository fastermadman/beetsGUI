// Engine test 5 (docs/design/build-plan.md): two moving waveforms over the long
// table, played for five minutes. Counts late frames, redraws of the table, and
// how far the picture's clock strays from the sound's.
import { useEffect, useRef, useState } from 'preact/hooks'
import type { Track } from '../contracts'
import { movingWaveform } from '../draw/moving'
import { Button } from '../parts/Button'
import { KeyLabel } from '../parts/KeyLabel'
import { Table, type TableColumn } from '../parts/Table'
import { barWaveform, clickBar } from '../testClicks'
import { formatDuration, t } from '../texts'

const MINUTES = 5
const LATE = 20 // ms between two frames
const SYNC = 17 // ms
const MESSAGE = 1000 // ms between two "I am here" messages, as the engine will send

/** `#/drawing?seconds=3` makes a short run, for test_drawing.py. */
const length = () => Number(new URLSearchParams(location.hash.split('?')[1]).get('seconds')) || MINUTES * 60

const ROWS = Array.from({ length: 10_000 }, (_, i) => ({
  id: i + 1, title: `Track ${i + 1}`, artist: `Artist ${i % 700}`, album: `Record ${i % 900}`,
  camelot: `${(i % 12) + 1}${i % 2 ? 'A' : 'B'}`, bpm: 118 + (i % 12), length: 240 + (i % 180), format: 'FLAC',
})) as Track[]

// Each time the table draws a row, one of these is counted.
let drawn = 0
const columns: TableColumn<Track>[] = [
  { id: 'title', title: t('library.title_col'), cell: (r) => (drawn++, r.title) },
  { id: 'artist', title: t('library.artist_col'), cell: (r) => r.artist },
  { id: 'album', title: t('library.record_col'), cell: (r) => r.album },
  { id: 'key', title: t('library.key_col'), cell: (r) => <KeyLabel code={r.camelot} coloured /> },
  { id: 'bpm', title: t('library.tempo_col'), figure: true, cell: (r) => r.bpm },
  { id: 'length', title: t('library.time_col'), figure: true, cell: (r) => formatDuration(r.length) },
  { id: 'format', title: t('library.file_col'), cell: (r) => r.format },
]

function LongTable() {
  return (
    <Table label={t('library.list')} columns={columns} rows={ROWS} rowId={(r) => r.id} current={null}
      sort={{ by: 'artist', down: false }} onSort={() => {}} onPick={() => {}} />
  )
}

/** Plays and draws until the time is up or `stop` is called. */
function run(canvases: HTMLCanvasElement[], say: (line: 'figures' | 'verdict', text: string) => void, done: () => void): () => void {
  const audio = new AudioContext()
  void audio.resume()
  const seconds = length()
  const start = audio.currentTime + 0.1
  const decks = [124, 126].map((bpm, i) => {
    const bar = clickBar(audio.sampleRate, bpm)
    const buffer = audio.createBuffer(1, bar.length, audio.sampleRate)
    buffer.copyToChannel(bar, 0)
    const source = new AudioBufferSourceNode(audio, { buffer, loop: true })
    source.connect(new GainNode(audio, { gain: 0.3 })).connect(audio.destination)
    source.start(start)
    return movingWaveform(canvases[i]!, barWaveform(bar, audio.sampleRate, seconds + 10))
  })

  /** Where the sound that is being heard is, and when that was. */
  const heard = () => {
    const stamp = audio.getOutputTimestamp?.()
    return stamp?.performanceTime
      ? { at: stamp.contextTime! - start, when: stamp.performanceTime }
      : { at: audio.currentTime - (audio.outputLatency || 0) - start, when: performance.now() }
  }

  let told: ReturnType<typeof heard> | null = null
  let before = 0
  let began = 0
  let frames = 0
  let late = 0
  let worst = 0
  let off = 0
  let redraws = 0
  let scrolled = 0
  let next = 0
  const scroll = () => (scrolled = performance.now())
  addEventListener('scroll', scroll, true)

  const status = () => {
    const share = frames ? (100 * late) / frames : 0
    say('figures', t('drawing.status', {
      seconds: Math.floor((before - began) / 1000), frames, late: share.toFixed(2),
      worst: Math.round(worst), redraws, clock: off.toFixed(1),
    }))
    return share < 1 && redraws === 0 && off < SYNC
  }
  const end = (verdict: 'drawing.pass' | 'drawing.fail' | 'drawing.hidden' | 'drawing.stopped') => {
    cancelAnimationFrame(next)
    removeEventListener('scroll', scroll, true)
    document.removeEventListener('visibilitychange', hidden)
    void audio.close()
    status()
    say('verdict', t(verdict))
    done()
  }
  const hidden = () => document.hidden && end('drawing.hidden')
  document.addEventListener('visibilitychange', hidden)

  const frame = (now: number) => {
    const message = !told || now - told.when >= MESSAGE ? heard() : null
    // Nothing is measured until sound is coming out.
    if (message && message.at > 0) {
      if (told) off = Math.max(off, Math.abs(told.at + (message.when - told.when) / 1000 - message.at) * 1000)
      told = message
    }
    if (told) {
      if (!began) began = now
      else {
        frames++
        if (now - before > LATE) late++
        worst = Math.max(worst, now - before)
        if (now - scrolled > 500) redraws += drawn
      }
      drawn = 0
      const at = Math.max(0, told.at + (now - told.when) / 1000)
      for (const draw of decks) draw(at)
      // Once a second, so that writing the figures does not cost frames.
      const second = Math.floor(now / 1000) !== Math.floor(before / 1000)
      before = now
      if (second) status()
      if (now - began >= seconds * 1000) return end(status() ? 'drawing.pass' : 'drawing.fail')
    }
    next = requestAnimationFrame(frame)
  }
  next = requestAnimationFrame(frame)
  return () => end('drawing.stopped')
}

export function DrawingTest() {
  const top = useRef<HTMLCanvasElement>(null)
  const bottom = useRef<HTMLCanvasElement>(null)
  const figures = useRef<HTMLParagraphElement>(null)
  const verdict = useRef<HTMLHeadingElement>(null)
  const stop = useRef<(() => void) | null>(null)
  const [running, setRunning] = useState(false)
  useEffect(() => () => stop.current?.(), [])

  const toggle = () => {
    if (stop.current) return stop.current()
    verdict.current!.textContent = ''
    setRunning(true)
    stop.current = run(
      [top.current!, bottom.current!],
      (line, text) => {
        const element = (line === 'figures' ? figures : verdict).current
        if (element) element.textContent = text
      },
      () => {
        stop.current = null
        setRunning(false)
      },
    )
  }

  return (
    <div class="library">
      <header class="bar">
        <h1>{t('drawing.title')}</h1>
        <Button kind="primary" onClick={toggle}>{t(running ? 'drawing.stop' : 'drawing.start')}</Button>
        <span class="count">{t('drawing.help')}</span>
      </header>
      <canvas ref={top} class="drawing-wave" />
      <canvas ref={bottom} class="drawing-wave" />
      {/* Both keep their height when empty, or the table would be resized mid-run. */}
      <p class="strip drawing-line" ref={figures} data-figures />
      <h2 class="strip drawing-line" ref={verdict} data-verdict />
      <LongTable />
    </div>
  )
}
