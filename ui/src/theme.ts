import { computed, effect, signal } from '@preact/signals'

export type Choice = 'system' | 'dark' | 'light'

const SAVED = 'segue.theme'
// Follows the Mac unless you chose, or ?theme= says otherwise.
const asked = new URLSearchParams(location.search).get('theme')
const system = matchMedia('(prefers-color-scheme: light)')
const systemLight = signal(system.matches)
system.addEventListener('change', (e) => (systemLight.value = e.matches))

const known = (value: string | null): Choice => (value === 'dark' || value === 'light' ? value : 'system')
export const chosen = signal<Choice>(known(asked ?? localStorage.getItem(SAVED)))
export const theme = computed(() => (chosen.value !== 'system' ? chosen.value : systemLight.value ? 'light' : 'dark'))

export function choose(value: Choice) {
  chosen.value = value
  localStorage.setItem(SAVED, value)
}

effect(() => {
  document.documentElement.dataset.theme = theme.value
})
