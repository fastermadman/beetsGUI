// Every action and its key, in one list. A screen never listens for keys itself.
// `npm run check:actions` fails when two actions share a key.
import { signal } from '@preact/signals'
import * as deck from './engine'
import { onDecks } from './engine'
import { closeFocus, current, focusOpen, focusSearch, markEnergy, move, onLibrary } from './library'
import { undo } from './message'
import { play, toggle } from './player'
import { look, record } from './records'
import { dismissNewest } from './parts/dismiss'
import { keepAsIs, pick, skip, useIt } from './needs'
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
  { id: 'search', label: t('library.search'), key: '/', run: () => onLibrary(focusSearch) || onDecks(focusSearch) },
  // Traktor's ⌘F. "/" does the same.
  { id: 'findtrack', label: t('library.search'), key: 'mod+f', run: () => onLibrary(focusSearch) || onDecks(focusSearch) },
  { id: 'playpause', label: t('action.playpause'), key: ' ', run: () => onLibrary(toggle) },
  // Enter plays the row in the Library and takes the suggestion in Needs you.
  { id: 'enter', label: t('action.playrow'), key: 'enter', run: () => onLibrary(() => current.value !== null && play(current.value, record.value?.tracks)) || useIt() },
  { id: 'up', label: t('action.up'), key: 'arrowup', run: () => onList(-1) },
  { id: 'down', label: t('action.down'), key: 'arrowdown', run: () => onList(1) },
  { id: 'pageup', label: t('action.pageup'), key: 'pageup', run: () => onList(-15) },
  { id: 'pagedown', label: t('action.pagedown'), key: 'pagedown', run: () => onList(15) },
  { id: 'first', label: t('action.first'), key: 'home', run: () => onList(-Infinity) },
  { id: 'last', label: t('action.last'), key: 'end', run: () => onList(Infinity) },
  // 1 to 5 mark energy in the Library and pick a suggestion in Needs you.
  ...[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => ({
    id: `pick${n}`, label: t('needs.pick', { number: n }), key: String(n),
    run: () => (n <= 5 && energy(n)) || pick(n - 1),
  })),
  { id: 'noenergy', label: t('energy.clear'), key: '0', run: () => energy(null) },
  ...ROUTES.filter((r) => r.icon && r.path !== '/prefs').map((r) => ({
    id: r.path, label: t(r.title), found: true, run: () => go(r.path),
  })),
  { id: 'prefs', label: t('place.prefs'), key: 'mod+,', found: true, run: () => go('/prefs') },
  { id: 'drawing', label: t('drawing.title'), found: true, run: () => go('/drawing') },
  { id: 'decks', label: t('decks.title'), found: true, run: () => go('/decks') },
  // Two decks: Traktor's default keyboard mapping. The top row is deck A, the home row deck B.
  // A and S are also Needs you's "keep as is" and "skip"; off the Two decks page they do that.
  { id: 'cue_a', label: t('decks.cue'), key: 'q', run: () => onDecks(() => deck.cue(0)) },
  { id: 'play_a', label: t('decks.play'), key: 'w', run: () => onDecks(() => deck.play(0)) },
  { id: 'back_a', label: t('decks.jump_back'), key: 'e', run: () => onDecks(() => deck.jump(0, -1)) },
  { id: 'on_a', label: t('decks.jump_on'), key: 'r', run: () => onDecks(() => deck.jump(0, 1)) },
  { id: 'slower_a', label: t('decks.nudge_back'), key: 't', run: () => onDecks(() => deck.nudge(0, -1)) },
  { id: 'faster_a', label: t('decks.nudge_on'), key: 'y', run: () => onDecks(() => deck.nudge(0, 1)) },
  { id: 'match_a', label: t('decks.match'), key: 'u', run: () => onDecks(() => deck.match(0)) },
  { id: 'loop_a', label: t('decks.loop_key'), key: '[', run: () => onDecks(() => deck.loop(0)) },
  { id: 'half_a', label: t('decks.half'), key: 'shift+o', run: () => onDecks(() => deck.resize(0, 0.5)) },
  { id: 'double_a', label: t('decks.double'), key: 'shift+p', run: () => onDecks(() => deck.resize(0, 2)) },
  { id: 'load_a', label: t('decks.load', { name: 'A' }), key: 'shift+arrowleft', run: () => onDecks(() => deck.put(0, current.value)) },
  { id: 'cue_b', label: t('decks.cue'), key: 'a', run: () => onDecks(() => deck.cue(1)) || keepAsIs() },
  { id: 'play_b', label: t('decks.play'), key: 's', run: () => onDecks(() => deck.play(1)) || skip() },
  { id: 'back_b', label: t('decks.jump_back'), key: 'd', run: () => onDecks(() => deck.jump(1, -1)) },
  // F is Traktor's jump on for deck B, and Focus in the Library.
  { id: 'on_b', label: t('decks.jump_on'), key: 'f', run: () => onDecks(() => deck.jump(1, 1)) || onLibrary(() => (focusOpen.value ? closeFocus() : (focusOpen.value = true))) },
  { id: 'slower_b', label: t('decks.nudge_back'), key: 'g', run: () => onDecks(() => deck.nudge(1, -1)) },
  { id: 'faster_b', label: t('decks.nudge_on'), key: 'h', run: () => onDecks(() => deck.nudge(1, 1)) },
  { id: 'match_b', label: t('decks.match'), key: 'j', run: () => onDecks(() => deck.match(1)) },
  { id: 'loop_b', label: t('decks.loop_key'), key: "'", run: () => onDecks(() => deck.loop(1)) },
  { id: 'half_b', label: t('decks.half'), key: 'shift+l', run: () => onDecks(() => deck.resize(1, 0.5)) },
  { id: 'double_b', label: t('decks.double'), key: 'shift+;', run: () => onDecks(() => deck.resize(1, 2)) },
  { id: 'load_b', label: t('decks.load', { name: 'B' }), key: 'shift+arrowright', run: () => onDecks(() => deck.put(1, current.value)) },
  { id: 'old', label: t('place.old'), found: true, run: () => location.assign('/old') },
]

/** False when no track is chosen on screen, so the key stays free. */
const energy = (level: number | null) =>
  !(look.value !== 'tracks' && !record.value) && current.value !== null && onLibrary(() => void markEnergy(level))

/** The arrows move in the list on screen; among albums and artists they stay the browser's. */
const onList = (by: number) =>
  onDecks(() => move(by)) ||
  (!(look.value !== 'tracks' && !record.value) && onLibrary(() => move(by, record.value?.tracks)))

/** How a key is written on a keycap. */
export const keycap = (key: string) =>
  key.replace('mod+', '⌘').replace('shift+', '⇧').replace('arrowleft', '←').replace('arrowright', '→')
    .replace('escape', 'Esc').toUpperCase().replace('ESC', 'Esc')

/** The keycap of an action, for the button that does the same. */
export const keyOf = (id: string) => keycap(actions().find((a) => a.id === id)!.key!)

// Traktor goes by where these sit, so on a Danish keyboard they are Å, Æ and Ø.
const BY_PLACE: Record<string, string> = { BracketLeft: '[', Semicolon: ';', Quote: "'" }

// Keys that still work while you type. ⌘Z stays the text field's own undo.
const WHILE_TYPING = new Set(['mod+k', 'mod+,', 'escape'])

export function listen() {
  addEventListener('keydown', (event) => {
    if (event.defaultPrevented || event.altKey) return
    // "/" needs Shift on some keyboards, so it counts as the same key with or without.
    const slash = event.key === '/'
    const key = (event.metaKey || event.ctrlKey ? 'mod+' : '') + (event.shiftKey && !slash ? 'shift+' : '') +
      (slash ? '/' : (BY_PLACE[event.code] ?? event.key.toLowerCase()))
    const typing = (event.target as Element).matches('input, textarea, select, [contenteditable]')
    if (typing && !WHILE_TYPING.has(key)) return
    // Space and Enter on a button or a link press it.
    if ((key === ' ' || key === 'enter') && (event.target as Element).closest('button, a, audio, [role="button"]')) return
    const action = actions().find((a) => a.key === key)
    if (action && action.run() !== false) event.preventDefault()
  })
}
