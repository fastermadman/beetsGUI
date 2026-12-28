// Every action and its key, in one list. A screen never listens for keys itself.
// `npm run check:actions` fails when two actions share a key.
import { signal } from '@preact/signals'
import * as deck from './engine'
import { onDecks } from './engine'
import { closeFocus, current, focusOpen, focusSearch, move, onLibrary } from './library'
import { undo } from './message'
import { play, toggle } from './player'
import { look, record } from './records'
import { dismissNewest } from './parts/dismiss'
import { go, ROUTES, where } from './router'
import { t } from './texts'

export const finding = signal(false)
// A shortcut can change the place under Find; it closes rather than stay on top.
where.subscribe(() => (finding.value = false))

export interface Action {
  id: string
  label: string
  /** 'mod' is ⌘ (Ctrl elsewhere), as in 'mod+k'. */
  key?: string
  /** Offered in Find. */
  found?: boolean
  /** Returns false when there was nothing to do, so the browser gets the key. */
  run: () => boolean | void
}

const inSet = (view: string) => () => {
  const { id } = where.value
  if (id === undefined) return false
  go(`/set/${id}/${view}`)
}

export const actions = (): Action[] => [
  { id: 'find', label: t('find.title'), key: 'mod+k', run: () => void (finding.value = !finding.value) },
  { id: 'back', label: t('action.back'), key: 'escape', run: dismissNewest },
  { id: 'undo', label: t('message.undo'), key: 'mod+z', run: undo },
  { id: 'shape', label: t('place.shape'), key: 'mod+1', run: inSet('shape') },
  { id: 'explore', label: t('place.explore'), key: 'mod+2', run: inSet('explore') },
  { id: 'timeline', label: t('place.timeline'), key: 'mod+3', run: inSet('timeline') },
  { id: 'play', label: t('place.play'), key: 'mod+4', run: inSet('play') },
  { id: 'search', label: t('library.search'), key: '/', run: () => onLibrary(focusSearch) },
  { id: 'focus', label: t('library.focus'), key: 'f', run: () => onLibrary(() => (focusOpen.value ? closeFocus() : (focusOpen.value = true))) },
  { id: 'playpause', label: t('action.playpause'), key: ' ', run: () => onLibrary(toggle) },
  { id: 'playrow', label: t('action.playrow'), key: 'enter', run: () => onLibrary(() => current.value !== null && play(current.value, record.value?.tracks)) },
  { id: 'up', label: t('action.up'), key: 'arrowup', run: () => onList(-1) },
  { id: 'down', label: t('action.down'), key: 'arrowdown', run: () => onList(1) },
  { id: 'pageup', label: t('action.pageup'), key: 'pageup', run: () => onList(-15) },
  { id: 'pagedown', label: t('action.pagedown'), key: 'pagedown', run: () => onList(15) },
  { id: 'first', label: t('action.first'), key: 'home', run: () => onList(-Infinity) },
  { id: 'last', label: t('action.last'), key: 'end', run: () => onList(Infinity) },
  ...ROUTES.filter((r) => r.icon && r.path !== '/prefs').map((r) => ({
    id: r.path, label: t(r.title), found: true, run: () => go(r.path),
  })),
  { id: 'prefs', label: t('place.prefs'), key: 'mod+,', found: true, run: () => go('/prefs') },
  { id: 'drawing', label: t('drawing.title'), found: true, run: () => go('/drawing') },
  { id: 'decks', label: t('decks.title'), found: true, run: () => go('/decks') },
  { id: 'play_a', label: t('decks.play'), key: 'q', run: () => onDecks(() => deck.play(0)) },
  { id: 'cue_a', label: t('decks.cue'), key: 'w', run: () => onDecks(() => deck.cue(0)) },
  { id: 'loop_a', label: t('decks.loop_key'), key: 'e', run: () => onDecks(() => deck.loop(0)) },
  { id: 'back_a', label: t('decks.jump_back'), key: 'a', run: () => onDecks(() => deck.jump(0, -1)) },
  { id: 'on_a', label: t('decks.jump_on'), key: 's', run: () => onDecks(() => deck.jump(0, 1)) },
  { id: 'slower_a', label: t('decks.nudge_back'), key: 'z', run: () => onDecks(() => deck.nudge(0, -1)) },
  { id: 'faster_a', label: t('decks.nudge_on'), key: 'x', run: () => onDecks(() => deck.nudge(0, 1)) },
  { id: 'play_b', label: t('decks.play'), key: 'u', run: () => onDecks(() => deck.play(1)) },
  { id: 'cue_b', label: t('decks.cue'), key: 'i', run: () => onDecks(() => deck.cue(1)) },
  { id: 'loop_b', label: t('decks.loop_key'), key: 'o', run: () => onDecks(() => deck.loop(1)) },
  { id: 'back_b', label: t('decks.jump_back'), key: 'j', run: () => onDecks(() => deck.jump(1, -1)) },
  { id: 'on_b', label: t('decks.jump_on'), key: 'k', run: () => onDecks(() => deck.jump(1, 1)) },
  { id: 'slower_b', label: t('decks.nudge_back'), key: 'n', run: () => onDecks(() => deck.nudge(1, -1)) },
  { id: 'faster_b', label: t('decks.nudge_on'), key: 'm', run: () => onDecks(() => deck.nudge(1, 1)) },
  { id: 'old', label: t('place.old'), found: true, run: () => location.assign('/old') },
]

/** The arrows move in the list on screen; among the covers they stay the browser's. */
const onList = (by: number) =>
  !(look.value === 'covers' && !record.value) && onLibrary(() => move(by, record.value?.tracks))

/** How a key is written on a keycap. */
export const keycap = (key: string) =>
  key.replace('mod+', '⌘').replace('escape', 'Esc').toUpperCase().replace('ESC', 'Esc')

// Keys that still work while you type. ⌘Z stays the text field's own undo.
const WHILE_TYPING = new Set(['mod+k', 'mod+,', 'escape'])

export function listen() {
  addEventListener('keydown', (event) => {
    if (event.defaultPrevented || event.altKey || (event.shiftKey && event.key !== '/')) return
    const key = (event.metaKey || event.ctrlKey ? 'mod+' : '') + event.key.toLowerCase()
    const typing = (event.target as Element).matches('input, textarea, select, [contenteditable]')
    if (typing && !WHILE_TYPING.has(key)) return
    // Space and Enter on a button or a link press it.
    if ((key === ' ' || key === 'enter') && (event.target as Element).closest('button, a, audio, [role="button"]')) return
    const action = actions().find((a) => a.key === key)
    if (action && action.run() !== false) event.preventDefault()
  })
}
