import type { Ref } from 'preact'

interface Props {
  title: string
  artist: string
  src: string
  problem?: string | null
  audioRef?: Ref<HTMLAudioElement>
  onEnded?: () => void
  onError?: () => void
}

/** What is playing, at the foot of the window. The system's own controls. */
export function Player({ title, artist, src, problem, audioRef, onEnded, onError }: Props) {
  return (
    <div class="player">
      <div class="player-what">
        <strong>{title}</strong>
        <small role={problem ? 'alert' : undefined}>{problem ?? artist}</small>
      </div>
      <audio ref={audioRef} src={src || undefined} controls autoPlay preload="metadata" onEnded={onEnded} onError={onError} />
    </div>
  )
}
