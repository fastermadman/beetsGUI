// A waveform that moves under a fixed playhead. It is drawn once, in tiles, and
// the tiles are then moved, as online maps do (docs/design/build-plan.md).
import { paintLayers, type Waveform } from './waveform'

const TILE = 512 // points
const SPEED = 100 // points for one second of sound
const COLUMNS = 150 // a second, as in contracts/waveform.md

/** Seconds into the sound, drawn over it. */
export interface Marks {
  loop_from: number | null
  loop_to: number | null
  cue: number
}

/** Returns the function that draws one frame, `seconds` into the sound. */
export function movingWaveform(canvas: HTMLCanvasElement, wave: Waveform): (seconds: number, marks?: Marks) => void {
  const context = canvas.getContext('2d')!
  const tiles = new Map<number, HTMLCanvasElement>()
  const perTile = (TILE / SPEED) * COLUMNS
  let ratio = 0
  let height = 0

  const tile = (index: number, tokens: CSSStyleDeclaration) => {
    let made = tiles.get(index)
    if (made) return made
    made = document.createElement('canvas')
    made.width = Math.round(TILE * ratio)
    made.height = height
    const from = Math.round(index * perTile)
    const count = Math.min(wave.columns, Math.round((index + 1) * perTile)) - from
    paintLayers(made.getContext('2d')!, tokens, wave, Math.round((made.width * count) / perTile), height, ratio, from, count)
    tiles.set(index, made)
    return made
  }

  return (seconds, marks) => {
    const scale = devicePixelRatio || 1
    const width = Math.round(canvas.clientWidth * scale)
    const tall = Math.round(canvas.clientHeight * scale)
    if (!width || !tall) return
    if (scale !== ratio || tall !== height) tiles.clear()
    ratio = scale
    height = tall
    if (canvas.width !== width || canvas.height !== tall) {
      canvas.width = width
      canvas.height = tall
    }
    const tokens = getComputedStyle(canvas)
    context.clearRect(0, 0, width, tall)
    const wide = Math.round(TILE * ratio)
    const start = width / 2 - seconds * SPEED * ratio // where second 0 is
    const last = Math.ceil(wave.columns / perTile)
    for (let i = Math.max(0, Math.floor(-start / wide)); i < last && start + i * wide < width; i++) {
      context.drawImage(tile(i, tokens), Math.round(start + i * wide), 0)
    }
    for (const i of tiles.keys()) if (start + (i + 2) * wide < 0) tiles.delete(i)
    context.fillStyle = tokens.getPropertyValue('--hand')
    if (marks) {
      const x = (at: number) => Math.round(start + at * SPEED * ratio)
      const line = Math.max(1, Math.round(ratio))
      if (marks.loop_from !== null && marks.loop_to !== null) {
        const [from, to] = [x(marks.loop_from), x(marks.loop_to)]
        context.globalAlpha = 0.16
        context.fillRect(from, 0, to - from, tall)
        context.globalAlpha = 1
        context.fillRect(from, 0, line, tall)
        context.fillRect(to, 0, line, tall)
      }
      context.fillRect(x(marks.cue) - 3 * line, 0, 7 * line, 4 * line)
    }
    context.fillRect(Math.round(width / 2), 0, Math.max(1, Math.round(ratio)), tall)
  }
}
