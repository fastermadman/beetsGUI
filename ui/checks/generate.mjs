// Writes the files that are made from another source. With --check it writes
// nothing and fails if one is out of date.
import { execFileSync } from 'node:child_process'
import { existsSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { compile } from 'json-schema-to-typescript'

const here = (path) => new URL(path, import.meta.url)

async function types() {
  let out = '// Generated from contracts/ by npm run gen. Do not edit.\n'
  for (const name of readdirSync(here('../../contracts/')).filter((f) => f.endsWith('.schema.json')).sort()) {
    const schema = JSON.parse(readFileSync(here(`../../contracts/${name}`), 'utf8'))
    delete schema.$id // or it, not the title, would name the type
    // additionalProperties false here only: a misspelled field must not type-check.
    out += '\n' + await compile(schema, name, { additionalProperties: false, bannerComment: '' })
  }
  return out
}

const files = {
  '../src/contracts.ts': await types(),
  '../src/texts/server.en.json': execFileSync('python3', [here('messages.py').pathname], { encoding: 'utf8' }),
}

const check = process.argv.includes('--check')
for (const [path, text] of Object.entries(files)) {
  const old = existsSync(here(path)) ? readFileSync(here(path), 'utf8') : ''
  if (old === text) continue
  if (!check) writeFileSync(here(path), text)
  else {
    console.error(`ui/${path.slice(3)} is out of date: run npm --prefix ui run gen`)
    process.exitCode = 1
  }
}
