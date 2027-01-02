import type { Ref } from 'preact'
import { useState } from 'preact/hooks'
import type { Waveform as WaveformData } from '../draw/waveform'
import { formatDuration, t } from '../texts'
import { Cover } from './Cover'
import { Icon } from './Icon'
import { Waveform } from './Waveform'

interface Props {
  title: string
  artist: string
  albumId: number | null
  src: string
  /** Seconds, for the time shown before the file is read. */
  length: number
  wave: WaveformData | null
  problem?: string | null
  audioRef?: Ref<HTMLAudioElement>
  onEnded?: () => void
  onError?: () => void
}

const STEP = 5 // seconds an arrow moves

/** What is playing, at the foot of the window: the track's own sound is the timeline. */
export function Player({ title, artist, albumId, src, length, wave, problem, audioRef, onEnded, onError }: Props) {
  const [at, setAt] = useState(0)
  const [duration, setDuration] = useState(0)
  const [paused, setPaused] = useState(true)
  const total = duration || length
  const share = total ? Math.min(1, at / total) : 0

  const audioOf = (from: Element) => from.closest('.player')!.querySelector('audio')!
  const seek = (from: Element, seconds: number) => {
    const to = Math.max(0, Math.min(total, seconds))
    audioOf(from).currentTime = to
    setAt(to)
  }
  const point = (event: PointerEvent) => {
    const box = event.currentTarget as HTMLElement
    const { left, width } = box.getBoundingClientRect()
    seek(box, ((event.clientX - left) / width) * total)
  }

  return (
    <div class="player">
      <button type="button" class="player-button" aria-label={t(paused ? 'player.play' : 'player.pause')}
        onClick={(e) => {
          const audio = audioOf(e.currentTarget)
          if (audio.paused) void audio.play().catch(() => {})
          else audio.pause()
        }}>
        <Icon name={paused ? 'play' : 'pause'} />
      </button>
      <div class="player-cover"><Cover key={albumId ?? title} albumId={albumId} title={title} size={200} /></div>
      <div class="player-what">
        <strong>{title}</strong>
        <small role={problem ? 'alert' : undefined}>{problem ?? artist}</small>
      </div>
      <div class="player-line" role="slider" tabIndex={0} aria-label={t('player.position')}
        aria-valuemin={0} aria-valuemax={Math.round(total)} aria-valuenow={Math.round(at)} aria-valuetext={formatDuration(at)}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId)
          point(e)
        }}
        onPointerMove={(e) => e.buttons && point(e)}
        onKeyDown={(e) => {
          if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
          e.preventDefault()
          seek(e.currentTarget, at + (e.key === 'ArrowLeft' ? -STEP : STEP))
        }}>
        <Waveform wave={wave} size="player" />
        <span class="player-played" style={{ width: `${share * 100}%` }} />
      </div>
      <span class="player-time">{formatDuration(at)} / {formatDuration(total)}</span>
      <audio ref={audioRef} src={src || undefined} autoPlay preload="metadata" onEnded={onEnded} onError={onError}
        onPlay={() => setPaused(false)} onPause={() => setPaused(true)}
        onEmptied={() => { setAt(0); setDuration(0); setPaused(true) }}
        onTimeUpdate={(e) => setAt(e.currentTarget.currentTime)}
        onDurationChange={(e) => setDuration(Number.isFinite(e.currentTarget.duration) ? e.currentTarget.duration : 0)} />
    </div>
  )
}
