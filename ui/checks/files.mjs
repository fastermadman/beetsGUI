import { readFileSync, readdirSync } from 'node:fs'
import { join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

export const ui = fileURLToPath(new URL('..', import.meta.url))

export const sources = (extensions) =>
  readdirSync(join(ui, 'src'), { recursive: true })
    .map((f) => `src/${String(f).replaceAll('\\', '/')}`)
    .filter((f) => extensions.some((e) => f.endsWith(e)))
    .concat('index.html')
    .filter((f) => extensions.some((e) => f.endsWith(e)))
    .sort()

export const read = (file) => readFileSync(join(ui, file), 'utf8')

export function report(problems) {
  for (const p of problems) console.error(`ui/${relative('.', p)}`)
  if (problems.length) process.exitCode = 1
}
