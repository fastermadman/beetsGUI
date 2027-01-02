// What has been added, in the Inbox: the latest run and everything it read.
import { signal } from '@preact/signals'
import { ask, latest, trouble, waiting, type Line } from '../importing'
import { checkJobs, job } from '../job'
import { inboxTab } from '../needs'
import { Button } from '../parts/Button'
import { Sheet } from '../parts/Sheet'
import { lookup, t } from '../texts'
import { addMusic } from './AddMusic'

const everything = signal<(Line & { files: number })[] | null>(null)

const failed = (error: unknown) => void (trouble.value = (error as Error).message)

async function openAll(run: string) {
  try {
    everything.value = (await ask<{ entries: (Line & { files: number })[] }>(`/import/runs/${run}`)).entries
  } catch (error) {
    failed(error)
  }
}

export function Done() {
  const last = latest.value
  const files = last?.summary.files
  const running = job.value?.kind === 'import' && last?.summary.status === 'running'
  const where = last?.paths.length === 1 ? last.paths[0]! : t('add.more', { path: last?.paths[0] ?? '', count: (last?.paths.length ?? 1) - 1 })
  return (
    <div class="view">
      {waiting.value > 0 && (
        <div class="box">
          <h2>{t('add.needs', { count: waiting.value })}</h2>
          <Button onClick={() => (inboxTab.value = 'questions')}>{t('add.answer')}</Button>
        </div>
      )}
      {last && files ? (
        <div class="box">
          <h2>{t(running ? 'add.reading' : 'add.last', { path: where })}</h2>
          <p role="status">{t('add.counts', { ...files })}</p>
          {!running && !last.summary.balanced && <p role="alert">{t('add.unaccounted')}</p>}
          <div class="row">
            {running && <Button onClick={() => void ask(`/jobs/${job.value!.id}/abort`, {}).then(checkJobs, failed)}>{t('add.stop')}</Button>}
            <Button onClick={() => void openAll(last.summary.run)}>{t('add.all')}</Button>
          </div>
          <ul class="lines">
            {last.recent.map((line) => <li key={line.id}>{lookup(line.code, line.values)}</li>)}
          </ul>
        </div>
      ) : (
        <>
          <p>{t('inbox.nothing_added')}</p>
          <Button kind="primary" onClick={addMusic}>{t('place.add')}</Button>
        </>
      )}
      {everything.value && (
        <div class="foot-sheet">
          <Sheet title={t('add.all')} onClose={() => (everything.value = null)}
            actions={<Button kind="primary" onClick={() => (everything.value = null)}>{t('add.close')}</Button>}>
            <ul class="lines scroll">
              {everything.value.map((entry) => (
                <li key={entry.id}>{entry.code ? lookup(entry.code, entry.values) : entry.values.folder} ({t('add.row_files', { count: entry.files })})</li>
              ))}
            </ul>
          </Sheet>
        </div>
      )}
    </div>
  )
}
