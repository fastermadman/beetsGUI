import type { Track } from '../contracts'
import { keyColours } from '../keys'
import { current } from '../library'
import { Button } from '../parts/Button'
import { Cover } from '../parts/Cover'
import { useDismiss } from '../parts/dismiss'
import { KeyLabel } from '../parts/KeyLabel'
import { Table, type TableColumn } from '../parts/Table'
import { play } from '../player'
import { opened, records, type Record } from '../records'
import { formatDuration, t } from '../texts'

export function Covers() {
  return (
    <ul class="covers">
      {records.value.map((r) => (
        <li key={r.id}>
          <button type="button" onClick={() => (opened.value = r.id)}>
            <Cover albumId={r.albumId} title={r.title} size={200} />
            <span class="cover-title">{r.title}</span>
            <span class="cover-artist">{r.artist}</span>
          </button>
        </li>
      ))}
    </ul>
  )
}

const columns = (): TableColumn<Track, string>[] => [
  { id: 'title', title: t('library.title_col'), cell: (r) => r.title },
  { id: 'artist', title: t('library.artist_col'), cell: (r) => r.artist },
  { id: 'album', title: t('library.record_col'), cell: (r) => r.album },
  { id: 'key', title: t('library.key_col'), cell: (r) => <KeyLabel code={r.camelot} coloured={keyColours.value} /> },
  { id: 'bpm', title: t('library.tempo_col'), figure: true, cell: (r) => r.bpm || <KeyLabel code={null} /> },
  { id: 'length', title: t('library.time_col'), figure: true, cell: (r) => formatDuration(r.length) },
  { id: 'format', title: t('library.file_col'), cell: (r) => r.format },
]

export function RecordPage({ record }: { record: Record }) {
  const close = () => void (opened.value = null)
  useDismiss(close)
  const start = (id: number) => play(id, record.tracks)
  return (
    <>
      <div class="record-head">
        <Cover key={record.id} albumId={record.albumId} title={record.title} size={600} />
        <div class="record-what">
          <h2>{record.title}</h2>
          <p>{record.artist}</p>
          <p>{t('library.count', { count: record.tracks.length })}</p>
          <div class="row">
            <Button kind="primary" onClick={() => start(record.tracks[0]!.id)}>{t('record.play')}</Button>
            <Button keycap="Esc" onClick={close}>{t('action.back')}</Button>
          </div>
        </div>
      </div>
      <Table label={record.title} columns={columns()} rows={record.tracks} rowId={(r) => r.id} current={current.value}
        sort={{ by: '', down: false }} onSort={() => {}} onPick={(id) => (current.value = id)} onOpen={start} />
    </>
  )
}
