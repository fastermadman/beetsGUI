// The page reads the shared example the way Rust does (contracts/waveform.md).
import { readFileSync } from 'node:fs'
import { runnerImport } from 'vite'

const { module } = await runnerImport(new URL('../src/draw/waveform.ts', import.meta.url).pathname)
const bytes = readFileSync(new URL('../../contracts/examples/waveform.sgwv', import.meta.url))
const wave = module.readWaveform(new Uint8Array(bytes).buffer)
const got = wave && [wave.sampleRate, wave.frames, wave.mp3Case, wave.columns, ...wave.data.slice(0, 4)].join()
if (got !== '44100,1176,4,4,200,60,20,230') {
  console.error(`ui/src/draw/waveform.ts: reads contracts/examples/waveform.sgwv as ${got}`)
  process.exitCode = 1
}
