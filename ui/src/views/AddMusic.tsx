import { signal } from '@preact/signals'
import '../add.css'
import { ask, refresh, trouble } from '../importing'
import { checkJobs } from '../job'
import { Button } from '../parts/Button'
import { Field } from '../parts/Field'
import { Popover } from '../parts/Popover'
import { Sheet } from '../parts/Sheet'
import { inboxTab } from '../needs'
import { go } from '../router'
import { t } from '../texts'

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
/** The sheet that adds music is open. */
export const adding = signal(false)

export function addMusic() {
  trouble.value = null
  adding.value = true
}

const failed = (error: unknown) => void (trouble.value = (error as Error).message)

async function start(paths: string[]) {
  if (!paths.length) return
  try {
    await ask('/import/start', {
      paths, mode: 'auto', handling: handling.value, incremental: incremental.value,
      singleton: singleton.value, log_path: logPath.value || null,
    })
    path.value = ''
    adding.value = false
    inboxTab.value = 'done'
    go('/inbox')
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
  adding.value = true // stays open only if it could not be started
  void start(paths)
}

/** A drop outside the desktop window: a browser does not say where the file is. */
export function droppedAnywhere() {
  over.value = false
  if (desktop.pywebview) return
  addMusic()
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
      <a href={`/old#do=${encodeURIComponent('startImport()')}`}>{t('place.old_open')}</a>
    </Popover>
  )
}

export function AddSheet() {
  return (
    <div class="foot-sheet" onDragOver={hold} onDragLeave={() => (over.value = false)}>
      <Sheet title={t('place.add')} onClose={() => (adding.value = false)}
        actions={
          <>
            <Button kind="primary" onClick={() => void choose('folder')}>{t('add.folder')}</Button>
            <Button onClick={() => void choose('file')}>{t('add.file')}</Button>
            <Button on={how.value} onClick={() => (how.value = !how.value)}>{t('add.how')}</Button>
            <Button kind="quiet" onClick={() => (adding.value = false)}>{t('add.close')}</Button>
          </>
        }>
        {how.value && <How />}
        <div class={over.value ? 'drop over' : 'drop'}>
          <h2>{t('add.drop')}</h2>
          <p>{t(`add.drop_${handling.value}`)}</p>
          {/* A form, so only Enter starts it: leaving the field must not. */}
          <form onSubmit={(e) => { e.preventDefault(); if (path.value.trim()) void start([path.value.trim()]) }}>
            <Field label={t('add.path')} value={path.value} onValue={(v) => (path.value = v)} />
          </form>
        </div>
        {trouble.value && <p role="alert">{t('add.error', { why: trouble.value })}</p>}
      </Sheet>
    </div>
  )
}
