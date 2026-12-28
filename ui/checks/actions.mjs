// Every key has one action (actions.ts), and no screen listens for keys itself.
import { read, report, sources } from './files.mjs'

const problems = []
const keys = [...read('src/actions.ts').matchAll(/\bkey: '([^']+)'/g)].map((m) => m[1])
for (const key of new Set(keys.filter((k, i) => keys.indexOf(k) !== i))) {
  problems.push(`src/actions.ts: two actions use "${key}": give one of them another key`)
}
for (const file of sources(['.ts', '.tsx'])) {
  if (file === 'src/actions.ts' || file.startsWith('src/parts/')) continue
  read(file).split('\n').forEach((line, i) => {
    if (/\bon[Kk]ey(Down|Up|Press)\b|['"]key(down|up|press)['"]/.test(line)) {
      problems.push(`${file}:${i + 1}: a key handler outside the action list: add an action in src/actions.ts`)
    }
  })
}
report(problems)
