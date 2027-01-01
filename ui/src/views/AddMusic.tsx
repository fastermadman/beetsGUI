import { useEffect } from 'preact/hooks'
import { signal } from '@preact/signals'
import '../add.css'
import { ask, latest, refresh, trouble, waiting, watchImports, type Line } from '../importing'
import { checkJobs, job } from '../job'
import { Button } from '../parts/Button'
import { Field } from '../parts/Field'
import { Popover } from '../parts/Popover'
import { Sheet } from '../parts/Sheet'
import { go } from '../router'
import { lookup, t } from '../texts'

type Handling = 'copy' | 'move' | 'keep'
const HANDLING: Handling[] = ['copy', 'move', 'keep']

// Not remembered: moving files must be chosen each time the app starts.
const handling = signal<Handling>('copy')
const incremental = signal(false)
const singleton = signal(false)
const logPath = signal('')
const how = signal(false)
const path = signal('')
const over = signal(false)
const everything = signal<(Line & { files: number })[] | null>(null)

const failed = (error: unknown) => void (trouble.value = (error as Error).message)

async function start(paths: string[]) {
  if (!paths.length) return
  try {
    await ask('/import/start', {
      paths, mode: 'auto', handling: handling.value, incremental: incremental.value,
      singleton: singleton.value, log_path: logPath.value || null,
    })
    path.value = ''
    checkJobs()
    await refresh(true)
  } catch (error) {
    failed(error)
  }
}

interface Window {
  /** Called by app.py with the full paths of what was dropped from Finder. */
  segueDrop?: (paths: string[]) => void
  pywebview?: { api?: { pick_path?: (kind: string) => Promise<{ ok: boolean; path?: string }> } }
}
const desktop = window as unknown as Window

desktop.segueDrop = (paths) => {
  go('/add')
  void start(paths)
}

/** A drop outside the desktop window: a browser does not say where the file is. */
export function droppedAnywhere() {
  over.value = false
  if (desktop.pywebview) return
  go('/add')
  trouble.value = t('add.no_path')
}

async function choose(kind: 'folder' | 'file') {
  try {
    const own = desktop.pywebview?.api?.pick_path
    const picked = own ? await own(kind) : await ask<{ ok: boolean; path?: string }>('/pick', { kind })
    if (picked.ok && picked.path) await start([picked.path])
  } catch (error) {
    failed(error)
  }
}

async function openAll(run: string) {
  try {
    everything.value = (await ask<{ entries: (Line & { files: number })[] }>(`/import/runs/${run}`)).entries
  } catch (error) {
    failed(error)
  }
}

// Lights up the drop box; the drop itself is taken in app.tsx.
const hold = (event: DragEvent) => {
  event.preventDefault()
  over.value = event.type === 'dragover'
}

function How() {
  return (
    <Popover onClose={() => (how.value = false)}>
      <h2>{t('add.files')}</h2>
      <div class="row">
        {HANDLING.map((as) => <Button key={as} on={handling.value === as} onClick={() => (handling.value = as)}>{t(`add.${as}`)}</Button>)}
      </div>
      <h2>{t('add.also')}</h2>
      <div class="row">
        <Button on={incremental.value} onClick={() => (incremental.value = !incremental.value)}>{t('add.incremental')}</Button>
        <Button on={singleton.value} onClick={() => (singleton.value = !singleton.value)}>{t('add.singleton')}</Button>
      </div>
      <Field label={t('add.log')} value={logPath.value} settled onValue={(v) => (logPath.value = v.trim())} />
      <p>{t('add.other')}</p>
      <a href="/old">{t('place.old_open')}</a>
    </Popover>
  )
}

export function AddMusic() {
  useEffect(watchImports, [])
  const last = latest.value
  const files = last?.summary.files
  const running = job.value?.kind === 'import' && last?.summary.status === 'running'
  const where = last?.paths.length === 1 ? last.paths[0]! : t('add.more', { path: last?.paths[0] ?? '', count: (last?.paths.length ?? 1) - 1 })
  return (
    <div class="view" onDragOver={hold} onDragLeave={() => (over.value = false)}>
      <div class="row">
        <h1>{t('place.add')}</h1>
        <Button on={how.value} onClick={() => (how.value = !how.value)}>{t('add.how')}</Button>
      </div>
      {how.value && <How />}
      <div class={over.value ? 'drop over' : 'drop'}>
        <h2>{t('add.drop')}</h2>
        <p>{t(`add.drop_${handling.value}`)}</p>
        <div class="row">
          <Button kind="primary" onClick={() => void choose('folder')}>{t('add.folder')}</Button>
          <Button onClick={() => void choose('file')}>{t('add.file')}</Button>
        </div>
        {/* A form, so only Enter starts it: leaving the field must not. */}
        <form onSubmit={(e) => { e.preventDefault(); if (path.value.trim()) void start([path.value.trim()]) }}>
          <Field label={t('add.path')} value={path.value} onValue={(v) => (path.value = v)} />
        </form>
      </div>
      {trouble.value && <p role="alert">{t('add.error', { why: trouble.value })}</p>}
      {waiting.value > 0 && (
        <div class="box">
          <h2>{t('add.needs', { count: waiting.value })}</h2>
          <Button onClick={() => go('/needs')}>{t('add.answer')}</Button>
        </div>
      )}
      {last && files && (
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
