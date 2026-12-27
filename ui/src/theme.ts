import { effect, signal } from '@preact/signals'

// Follows the Mac unless ?theme= or a switch says otherwise.
const asked = new URLSearchParams(location.search).get('theme')
const system = matchMedia('(prefers-color-scheme: light)')

export const theme = signal<'dark' | 'light'>(
  asked === 'light' || asked === 'dark' ? asked : system.matches ? 'light' : 'dark')

if (!asked) system.addEventListener('change', (e) => (theme.value = e.matches ? 'light' : 'dark'))
effect(() => {
  document.documentElement.dataset.theme = theme.value
})
