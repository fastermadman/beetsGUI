// Hash addresses (app-shell-140.md, look.md). The page knows where it is from
// the hash alone, so reload, back and forward work without the server.
import { computed, signal } from '@preact/signals'
import type { IconName } from './parts/Icon'
import type { TextCode } from './texts'

export interface Route {
  /** `:name` stands for one piece of the address. */
  path: string
  title: TextCode
  icon?: IconName
  /** Stays alive when you leave, so scroll and loaded data survive. */
  keep?: boolean
}

export const ROUTES: Route[] = [
  { path: '/add', title: 'place.add', icon: 'add' },
  { path: '/needs', title: 'place.needs', icon: 'needs' },
  { path: '/new', title: 'place.new', icon: 'new' },
  { path: '/library', title: 'place.library', icon: 'library', keep: true },
  { path: '/listen', title: 'place.listen', icon: 'listen' },
  { path: '/health', title: 'place.health', icon: 'health' },
  { path: '/history', title: 'place.history', icon: 'history' },
  { path: '/export', title: 'place.export', icon: 'export' },
  { path: '/prefs', title: 'place.prefs', icon: 'prefs' },
  { path: '/set/:id/shape', title: 'place.shape' },
  { path: '/set/:id/explore', title: 'place.explore', keep: true },
  { path: '/set/:id/timeline', title: 'place.timeline' },
  { path: '/set/:id/play', title: 'place.play' },
  { path: '/parts', title: 'parts.title' },
  { path: '/drawing', title: 'drawing.title' },
  { path: '/decks', title: 'decks.title' },
]

const HOME = '/add' // first launch (approved 2026-11-17)
const LAST = 'segue.last'
const MAX_KEPT = 3

export interface Where {
  /** The address without '#' and without what follows '?'. */
  path: string
  route: Route | null
  id?: string
}

export function match(path: string): Where {
  const pieces = path.split('/')
  for (const route of ROUTES) {
    const wanted = route.path.split('/')
    if (wanted.length === pieces.length && wanted.every((w, i) => (w.startsWith(':') ? !!pieces[i] : w === pieces[i]))) {
      const at = wanted.indexOf(':id')
      return { path, route, id: at < 0 ? undefined : pieces[at] }
    }
  }
  return { path, route: null }
}

function read(): Where {
  const path = location.hash.slice(1).split('?')[0] ?? ''
  return match(path || HOME)
}

if (!location.hash) history.replaceState(null, '', `#${localStorage.getItem(LAST) ?? HOME}`)

export const where = signal(read())
/** Addresses of the views that are still alive, the most recently used last. */
export const kept = signal<string[]>(where.value.route?.keep ? [where.value.path] : [])
export const inSet = computed(() => where.value.id !== undefined)

const TESTS = ['/parts', '/drawing', '/decks']

function remember(at: Where) {
  if (at.route && !TESTS.includes(at.path)) localStorage.setItem(LAST, at.path)
}

remember(where.value)
addEventListener('hashchange', () => {
  const next = read()
  if (next.route?.keep) kept.value = [...kept.value.filter((p) => p !== next.path), next.path].slice(-MAX_KEPT)
  remember(next)
  where.value = next
})

export const go = (path: string) => {
  location.hash = path
}
