// Hash addresses (app-shell-140.md, look.md). The page knows where it is from
// the hash alone, so reload, back and forward work without the server.
import { signal } from '@preact/signals'
import type { IconName } from './parts/Icon'
import type { TextCode } from './texts'

export interface Route {
  path: string
  title: TextCode
  icon?: IconName
  /** Stays alive when you leave, so scroll and loaded data survive. */
  keep?: boolean
}

export const ROUTES: Route[] = [
  { path: '/library', title: 'place.library', icon: 'library', keep: true },
  { path: '/inbox', title: 'place.inbox', icon: 'needs' },
  { path: '/settings', title: 'place.settings', icon: 'prefs' },
  { path: '/parts', title: 'parts.title' },
]

const HOME = '/library'
const LAST = 'segue.last'
const MAX_KEPT = 3

export interface Where {
  /** The address without '#' and without what follows '?'. */
  path: string
  route: Route
}

const routeAt = (path: string) => ROUTES.find((r) => r.path === path)
export const match = (path: string): Where => ({ path, route: routeAt(path)! })

/** An address that leads nowhere, such as a place that is gone, is the Library. */
function read(): Where {
  const path = location.hash.slice(1).split('?')[0] ?? ''
  if (routeAt(path)) return match(path)
  history.replaceState(null, '', `#${HOME}`)
  return match(HOME)
}

if (!location.hash) history.replaceState(null, '', `#${localStorage.getItem(LAST) ?? HOME}`)

export const where = signal(read())
/** Addresses of the views that are still alive, the most recently used last. */
export const kept = signal<string[]>(where.value.route.keep ? [where.value.path] : [])
function remember(at: Where) {
  if (at.path !== '/parts') localStorage.setItem(LAST, at.path)
}

remember(where.value)
addEventListener('hashchange', () => {
  const next = read()
  if (next.route.keep) kept.value = [...kept.value.filter((p) => p !== next.path), next.path].slice(-MAX_KEPT)
  remember(next)
  where.value = next
})

export const go = (path: string) => {
  location.hash = path
}
