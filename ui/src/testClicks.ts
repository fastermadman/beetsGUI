// Invented sound for the drawing test: a kick on each beat and a hat between.
// The picture is measured from the very samples that play.
import type { Waveform } from './draw/waveform'

export function clickBar(rate: number, bpm: number): Float32Array<ArrayBuffer> {
  const beat = (60 / bpm) * rate
  const bar = new Float32Array(Math.round(4 * beat))
  const hit = (at: number, hz: number, length: number, level: number) => {
    for (let i = 0; i < length * rate && at + i < bar.length; i++) {
      bar[at + i]! += level * Math.sin((2 * Math.PI * hz * i) / rate) * (1 - i / (length * rate))
    }
  }
  for (let b = 0; b < 4; b++) {
    hit(Math.round(b * beat), b ? 60 : 110, 0.12, 0.9)
    hit(Math.round((b + 0.5) * beat), 6000, 0.04, 0.4)
  }
  return bar
}

/** `seconds` of the looping bar as a waveform, 150 columns a second. */
export function barWaveform(bar: Float32Array, rate: number, seconds: number): Waveform {
  const columns = seconds * 150
  const data = new Uint8Array(columns * 4)
  const byte = (level: number) => Math.round(255 * Math.sqrt(Math.min(1, level)))
  for (let c = 0; c < columns; c++) {
    const from = Math.ceil((c * rate) / 150)
    const to = Math.ceil(((c + 1) * rate) / 150)
    let peak = 0
    let sum = 0
    for (let i = from; i < to; i++) {
      const sample = bar[i % bar.length]!
      peak = Math.max(peak, Math.abs(sample))
      sum += sample * sample
    }
    const rms = byte(Math.sqrt(sum / (to - from)))
    // The kick is low and the hat high; a real file has all three from engine/peaks.
    const high = peak <= 0.45
    data.set([high ? 0 : rms, high ? 0 : rms >> 1, high ? rms : 0, byte(peak)], c * 4)
  }
  return { sampleRate: rate, frames: seconds * rate, mp3Case: 0, columns, data }
}
