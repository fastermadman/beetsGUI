// Reads a waveform file (contracts/waveform.md) and draws it. Colour means
// sound: three mirrored layers in the sound colours, low behind and widest.

export interface Waveform {
  sampleRate: number
  frames: number
  /** 0 when not an MP3, else cases A to D as 1 to 4. */
  mp3Case: number
  columns: number
  /** low, mid, high and peak for each column, 0 to 255. */
  data: Uint8Array
}

const HEADER = 24

/** null when it is not a version 1 waveform file, or is cut short. */
export function readWaveform(buffer: ArrayBuffer): Waveform | null {
  if (buffer.byteLength < HEADER) return null
  const view = new DataView(buffer)
  if (view.getUint32(0) !== 0x53475756 /* SGWV */ || view.getUint16(4, true) !== 1) return null
  const columns = view.getUint32(20, true)
  if (buffer.byteLength !== HEADER + columns * 4) return null
  return {
    sampleRate: view.getUint32(8, true),
    frames: Number(view.getBigUint64(12, true)),
    mp3Case: view.getUint8(6),
    columns,
    data: new Uint8Array(buffer, HEADER),
  }
}

// How much of the height each layer may take, so that the ones behind stay visible.
const LAYERS = [
  { band: 0, share: 1, colour: '--wave-low' },
  { band: 1, share: 0.78, colour: '--wave-mid' },
  { band: 2, share: 0.46, colour: '--wave-high' },
]

/** The loudest column behind each of `width` points, so no beat is lost between two pixels. */
function loudest(wave: Waveform, band: number, width: number, first: number, count: number): number[] {
  return Array.from({ length: width }, (_, i) => {
    const from = first + Math.floor((i * count) / width)
    const to = Math.max(from + 1, first + Math.floor(((i + 1) * count) / width))
    let level = 0
    for (let c = from; c < to; c++) level = Math.max(level, wave.data[c * 4 + band] ?? 0)
    return level / 255
  })
}

/** Fills the canvas. With nothing to draw, a dashed line: unknown stays unknown. */
export function drawWaveform(canvas: HTMLCanvasElement, wave: Waveform | null): void {
  const ratio = devicePixelRatio || 1
  const width = Math.round(canvas.clientWidth * ratio)
  const height = Math.round(canvas.clientHeight * ratio)
  const context = canvas.getContext('2d')
  if (!context || !width || !height) return
  canvas.width = width
  canvas.height = height
  const tokens = getComputedStyle(canvas)
  const middle = height / 2
  if (!wave || !wave.columns) {
    context.strokeStyle = tokens.getPropertyValue('--plan')
    context.lineWidth = ratio
    context.setLineDash([4 * ratio, 4 * ratio])
    context.moveTo(0, middle)
    context.lineTo(width, middle)
    context.stroke()
    return
  }
  paintLayers(context, tokens, wave, width, height, ratio)
}

/** The three layers of `count` columns from `first`, over `width` by `height` device pixels. */
export function paintLayers(
  context: CanvasRenderingContext2D, tokens: CSSStyleDeclaration, wave: Waveform,
  width: number, height: number, ratio: number, first = 0, count = wave.columns,
): void {
  const middle = height / 2
  for (const layer of LAYERS) {
    const half = loudest(wave, layer.band, width, first, count)
      .map((level) => Math.max(ratio / 2, level * layer.share * middle))
    context.fillStyle = tokens.getPropertyValue(layer.colour)
    context.beginPath()
    half.forEach((h, x) => context.lineTo(x + 0.5, middle - h))
    for (let x = width - 1; x >= 0; x--) context.lineTo(x + 0.5, middle + (half[x] ?? 0))
    context.fill()
  }
}
