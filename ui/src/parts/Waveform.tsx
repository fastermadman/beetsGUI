import { effect } from '@preact/signals'
import { useEffect, useRef } from 'preact/hooks'
import { drawWaveform, type Waveform as Data } from '../draw/waveform'
import { t } from '../texts'
import { theme } from '../theme'

interface Props {
  /** null while the file has not been read yet, or cannot be. */
  wave: Data | null
  size?: 'row' | 'large' | 'player'
}

export function Waveform({ wave, size = 'row' }: Props) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const canvas = ref.current
    if (!canvas) return
    const draw = () => drawWaveform(canvas, wave)
    const resize = new ResizeObserver(draw)
    resize.observe(canvas)
    // A canvas keeps its old colours, so a change of theme draws it again. The
    // theme's own effect has set the new tokens before the next frame.
    const stop = effect(() => {
      void theme.value
      requestAnimationFrame(draw)
    })
    return () => {
      resize.disconnect()
      stop()
    }
  }, [wave])
  return <canvas ref={ref} class={`wave wave-${size}`} role="img" aria-label={t(wave ? 'waveform.shown' : 'waveform.none')} />
}
