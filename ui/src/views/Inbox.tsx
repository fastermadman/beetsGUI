// The Inbox: the questions only you can answer, and what is done.
import { useEffect } from 'preact/hooks'
import '../add.css'
import { items, refresh, trouble, waiting, watchImports } from '../importing'
import { inboxTab, show } from '../needs'
import { Button } from '../parts/Button'
import { t } from '../texts'
import { Done } from './Done'
import { Questions } from './Questions'

export function Inbox() {
  useEffect(() => {
    show(null)
    let here = true
    // Which half to open on is known once the ledger has answered.
    void refresh(false).then(() => {
      if (here) inboxTab.value ??= waiting.value > 0 ? 'questions' : 'done'
    })
    const stop = watchImports()
    return () => {
      here = false
      stop()
      inboxTab.value = null
    }
  }, [])
  const left = items.value?.filter((i) => !i.answered).length ?? waiting.value
  const tab = inboxTab.value
  return (
    <div class="needs">
      <header class="bar">
        <h1>{t('place.inbox')}</h1>
        <div class="row">
          <Button on={tab === 'questions'} onClick={() => (inboxTab.value = 'questions')}>{t('inbox.questions')}</Button>
          <Button on={tab === 'done'} onClick={() => (inboxTab.value = 'done')}>{t('inbox.done')}</Button>
        </div>
        {left > 0 && <span class="count">{t('needs.left', { count: left })}</span>}
      </header>
      {trouble.value && <p class="strip" role="alert">{t('add.error', { why: trouble.value })}</p>}
      {tab === 'questions' ? <Questions /> : tab === 'done' && <Done />}
    </div>
  )
}
