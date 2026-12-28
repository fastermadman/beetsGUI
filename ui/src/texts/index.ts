// The one way a text reaches the screen (#184). en.json holds the screens' texts,
// server.en.json is generated from the Python MESSAGES lists (npm run gen).
// Another language is one more file with the same codes.
import { signal } from '@preact/signals'
import en from './en.json'
import server from './server.en.json'

type Entry = string | { one: string; other: string }
export type Values = Record<string, string | number>
export type TextCode = keyof typeof en | keyof typeof server

const english: Record<string, Entry> = { ...server, ...en }
const catalogues: Record<string, Record<string, Entry>> = { en: english }

const system = navigator.language.split('-')[0] ?? 'en'
export const language = system in catalogues ? system : 'en'

/** Testing only: every text 40 % longer, to show what a translation would break. */
export const longer = signal(new URLSearchParams(location.search).has('longer'))

function stretch(text: string): string {
  const extra = 'lorem ipsum dolor sit amet '.repeat(20).slice(0, Math.ceil(text.length * 0.4))
  return `${text} ${extra.trim()}`
}

/** A code from the server, which may be newer than this page. Never empty. */
export function lookup(code: string, values: Values = {}): string {
  const entry = catalogues[language]?.[code] ?? english[code] ?? code
  const form = typeof entry === 'string'
    ? entry
    : new Intl.PluralRules(language).select(Number(values.count)) === 'one' ? entry.one : entry.other
  const text = form.replace(/\{(\w+)\}/g, (_, name: string) => {
    const value = values[name]
    return typeof value === 'number' ? new Intl.NumberFormat(language).format(value) : value ?? '?'
  })
  return longer.value ? stretch(text) : text
}

export const t = (code: TextCode, values?: Values): string => lookup(code, values)

export const formatDate = (date: Date): string =>
  new Intl.DateTimeFormat(language, { dateStyle: 'medium' }).format(date)

/** 245 -> "4:05", 3845 -> "1:04:05" */
export function formatDuration(seconds: number): string {
  const whole = Math.round(seconds)
  const two = (n: number) => String(n).padStart(2, '0')
  const h = Math.floor(whole / 3600)
  const m = Math.floor(whole / 60) % 60
  return h ? `${h}:${two(m)}:${two(whole % 60)}` : `${m}:${two(whole % 60)}`
}
