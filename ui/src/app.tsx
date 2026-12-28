import { signal } from '@preact/signals'
import { PartsPage } from './parts/PartsPage'
import { t } from './texts'

const route = signal(location.hash)
addEventListener('hashchange', () => (route.value = location.hash))

// Almost empty on purpose: the sidebar and the places arrive with #140.
export function App() {
  if (route.value === '#parts') return <PartsPage />
  return (
    <main>
      <h1>{t('app.name')}</h1>
      <p>{t('app.empty')}</p>
      <a href="#parts">{t('parts.title')}</a>
    </main>
  )
}
