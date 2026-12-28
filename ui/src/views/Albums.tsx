import { keyColours } from '../keys'
import { current } from '../library'
import { Button } from '../parts/Button'
import { Cover } from '../parts/Cover'
import { useDismiss } from '../parts/dismiss'
import { Table } from '../parts/Table'
import { play } from '../player'
import { artists, opened, openedArtist, records, type Record } from '../records'
import { t } from '../texts'
import { columns } from './columns'

export function Albums({ list = records.value }: { list?: Record[] }) {
  return (
    <ul class="covers">
      {list.map((r) => (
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

export function Artists() {
  return (
    <ul class="artists">
      {artists.value.map((a) => (
        <li key={a.name}>
          <button type="button" onClick={() => (openedArtist.value = a.name)}>
            <Cover key={a.records[0]!.id} albumId={a.records[0]!.albumId} title={a.name} size={200} />
            <span class="cover-title">{a.name}</span>
            <span class="artist-counts">
              {t('library.album_count', { count: a.records.length })}, {t('library.count', { count: a.tracks })}
            </span>
          </button>
        </li>
      ))}
    </ul>
  )
}

export function ArtistPage({ name }: { name: string }) {
  const close = () => void (openedArtist.value = null)
  useDismiss(close)
  const own = artists.value.find((a) => a.name === name)
  return (
    <>
      <div class="bar">
        <h2>{name}</h2>
        <Button keycap="Esc" onClick={close}>{t('action.back')}</Button>
      </div>
      <Albums list={own?.records ?? []} />
    </>
  )
}

export function AlbumPage({ record }: { record: Record }) {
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
        sort={{ by: '' as const, down: false }} onSort={() => {}} onPick={(id) => (current.value = id)} onOpen={start} />
    </>
  )
}
