import { useEffect } from 'preact/hooks'
import type { Track } from '../contracts'
import { keyColours, keyName, notation } from '../keys'
import {
  clearFocus, closeFocus, current, focusOpen, keyCounts, keys, load, NO_KEY, problem, queryProblem, raw,
  search, searchBox, shown, sort, sortBy, tempo, toggleKey, tracks, type Column,
} from '../library'
import { play } from '../player'
import { Button } from '../parts/Button'
import { Chip } from '../parts/Chip'
import { Field } from '../parts/Field'
import { KeyLabel } from '../parts/KeyLabel'
import { Popover } from '../parts/Popover'
import { Table, type TableColumn } from '../parts/Table'
import { Wheel } from '../parts/Wheel'
import { Covers, RecordPage } from './Records'
import { look, lookAs, record } from '../records'
import { formatDuration, t } from '../texts'

const columns = (): TableColumn<Track, Column>[] => [
  { id: 'title', title: t('library.title_col'), cell: (r) => r.title },
  { id: 'artist', title: t('library.artist_col'), cell: (r) => r.artist },
  { id: 'album', title: t('library.record_col'), cell: (r) => r.album },
  { id: 'key', title: t('library.key_col'), cell: (r) => <KeyLabel code={r.camelot} coloured={keyColours.value} /> },
  { id: 'bpm', title: t('library.tempo_col'), figure: true, cell: (r) => r.bpm || <KeyLabel code={null} /> },
  { id: 'length', title: t('library.time_col'), figure: true, cell: (r) => formatDuration(r.length) },
  { id: 'format', title: t('library.file_col'), cell: (r) => r.format },
]

const bpm = (text: string) => (text.trim() && Number.isFinite(+text) ? +text : null)

function Focus() {
  const { from, to } = tempo.value
  return (
    <div class="focus">
      <Popover onClose={closeFocus}>
        <div class="focus-keys">
          <div class="row">
            <h2>{t('library.keys')}</h2>
            <Button on={keyColours.value} onClick={() => (keyColours.value = !keyColours.value)}>{t('library.colours')}</Button>
          </div>
          <Wheel counts={keyCounts.value} chosen={keys.value} none={NO_KEY} onToggle={toggleKey} />
        </div>
        <div class="focus-rest">
          <h2>{t('library.tempo')}</h2>
          <div class="row">
            <Field type="number" label={t('library.from')} value={from === null ? '' : String(from)} settled
              onValue={(v) => (tempo.value = { ...tempo.value, from: bpm(v) })} />
            <Field type="number" label={t('library.to')} value={to === null ? '' : String(to)} settled
              onValue={(v) => (tempo.value = { ...tempo.value, to: bpm(v) })} />
          </div>
          <Field label={t('library.raw')} value={raw.value} settled onValue={(v) => (raw.value = v)} />
          <p>{t('library.raw_help')}</p>
        </div>
      </Popover>
    </div>
  )
}

function Chips() {
  const { from, to } = tempo.value
  const chosen = [...keys.value].map((k) => (k === NO_KEY ? t('library.no_key') : keyName(k, notation.value)))
  return (
    <>
      {chosen.length > 0 && <Chip label={chosen.join(', ')} onRemove={() => (keys.value = new Set())} />}
      {(from !== null || to !== null) && (
        <Chip label={t('library.chip_tempo', { from: from ?? '…', to: to ?? '…' })} onRemove={() => (tempo.value = { from: null, to: null })} />
      )}
      {raw.value && <Chip label={raw.value} onRemove={() => (raw.value = '')} />}
    </>
  )
}

export function Library() {
  useEffect(() => void load(), [])
  const all = tracks.value
  const list = shown.value
  const failed = problem.value
  const one = record.value
  return (
    <div class="library">
      <header class="bar">
        <h1>{t('place.library')}</h1>
        <div class="row">
          <Button on={look.value === 'covers'} onClick={() => lookAs('covers')}>{t('library.covers')}</Button>
          <Button on={look.value === 'tracks'} onClick={() => lookAs('tracks')}>{t('library.tracks')}</Button>
        </div>
        <Field type="search" label={t('library.search')} value={search.value} keycap="/" inputRef={searchBox}
          onValue={(v) => (search.value = v)} />
        <Button on={focusOpen.value} keycap="F" onClick={() => (focusOpen.value = !focusOpen.value)}>{t('library.focus')}</Button>
        <Chips />
        <span class="count">
          {all && (list.length === all.length ? t('library.count', { count: all.length }) : t('library.count_of', { shown: list.length, count: all.length }))}
        </span>
      </header>
      {queryProblem.value && <p class="strip" role="alert">{t('library.bad_query', { why: queryProblem.value })}</p>}
      {failed && <p class="strip" role="alert">{t('library.failed', { why: failed })}</p>}
      {focusOpen.value && <Focus />}
      {one ? <RecordPage record={one} />
        : !all ? !failed && <p class="strip">{t('library.loading')}</p>
        : !all.length ? <div class="view"><h2>{t('library.empty')}</h2><a href="#/add">{t('place.add')}</a></div>
          : !list.length ? <div class="view"><h2>{t('library.nothing')}</h2><Button onClick={clearFocus}>{t('library.clear')}</Button></div>
            : look.value === 'covers' ? <Covers /> : (
              <Table label={t('library.list')} columns={columns()} rows={list} rowId={(r) => r.id} current={current.value}
                sort={sort.value} onSort={sortBy} onPick={(id) => (current.value = id)} onOpen={play} />
            )}
    </div>
  )
}
