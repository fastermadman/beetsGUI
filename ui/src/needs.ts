// The question on screen in Needs you, and what its keys do (actions.ts).
import { computed, signal } from '@preact/signals'
import { ask, items, refresh, trouble, type Parked } from './importing'
import { checkJobs } from './job'
import { where } from './router'

/** Which half of the Inbox is shown; null when you are not there. */
export const inboxTab = signal<'questions' | 'done' | null>(null)
const chosen = signal<string | null>(null)
export const candidate = signal(0)
export const confirming = signal(false)
export const searching = signal(false)
export const releaseId = signal('')

/** The record chosen, or else the first one still open. */
export const current = computed(() => {
  const list = items.value ?? []
  return list.find((i) => i.id === chosen.value) ?? list.find((i) => !i.answered) ?? list[0] ?? null
})

export function show(id: string | null) {
  chosen.value = id
  candidate.value = 0
  confirming.value = false
  searching.value = false
  releaseId.value = ''
}

export async function answer(item: Parked, choice: string, more: Record<string, unknown> = {}) {
  const list = items.value ?? []
  const at = list.findIndex((i) => i.id === item.id)
  const next = [...list.slice(at + 1), ...list.slice(0, at)].find((i) => !i.answered && i.id !== item.id)
  try {
    await ask(`/parked/${item.id}/resolve`, { choice, ...more })
    items.value = list.map((i) => (i.id === item.id ? { ...i, answered: true } : i))
    show(next?.id ?? null)
    checkJobs()
    await refresh(true)
  } catch (error) {
    trouble.value = (error as Error).message
  }
}

/** What Enter does: the one filled button. */
export function primary(item: Parked): string {
  if (item.question?.kind === 'duplicate') return item.question.recommendation === 'remove' ? 'remove' : 'skip'
  if (item.choices.includes('apply')) return 'apply'
  return item.choices.includes('asis') ? 'asis' : 'retry'
}

export function give(item: Parked, choice: string) {
  if (choice === 'remove') confirming.value = true
  else void answer(item, choice, choice === 'apply' ? { candidate: candidate.value } : {})
}

/** Runs a key on the open question; false leaves the key to the browser. */
function onQuestion(run: (item: Parked) => boolean | void): boolean {
  const item = current.value
  if (where.value.path !== '/inbox' || inboxTab.value !== 'questions' || !item || item.answered || confirming.value) return false
  return run(item) !== false
}

const offered = (choice: string) => () =>
  onQuestion((item) => (item.choices.includes(choice) ? give(item, choice) : false))

export const useIt = () => {
  // Enter on a button or link presses that one; a suggestion is only chosen with it.
  if (document.activeElement?.matches('a, button:not([data-pick])')) return false
  return onQuestion((item) => give(item, primary(item)))
}
export const skip = offered('skip')
/** For two copies, "as it is" is keeping both. */
export const keepAsIs = () =>
  onQuestion((item) => {
    const choice = ['asis', 'keep'].find((c) => item.choices.includes(c))
    return choice ? give(item, choice) : false
  })
export const pick = (index: number) =>
  onQuestion((item) => (item.question?.candidates?.[index] ? void (candidate.value = index) : false))
