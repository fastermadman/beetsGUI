// The columns of a track list, the same in the Library and on an album's page.
import type { Track } from '../contracts'
import { keyColours } from '../keys'
import type { Column } from '../library'
import { Cover } from '../parts/Cover'
import { Energy, type Level } from '../parts/Energy'
import { KeyLabel } from '../parts/KeyLabel'
import type { TableColumn } from '../parts/Table'
import { formatDuration, t } from '../texts'

export const columns = (): TableColumn<Track, Column>[] => [
  {
    id: 'title', title: t('library.title_col'),
    cell: (r) => <span class="titled"><Cover key={r.album_id ?? r.id} albumId={r.album_id} title={r.album || r.title} size={200} /><span class="name">{r.title}</span></span>,
  },
  { id: 'artist', title: t('library.artist_col'), cell: (r) => r.artist },
  { id: 'album', title: t('library.record_col'), cell: (r) => r.album },
  { id: 'key', title: t('library.key_col'), cell: (r) => <KeyLabel code={r.camelot} coloured={keyColours.value} /> },
  { id: 'bpm', title: t('library.tempo_col'), figure: true, cell: (r) => r.bpm || <KeyLabel code={null} /> },
  { id: 'energy', title: t('library.energy_col'), cell: (r) => <Energy level={(r.energy ?? null) as Level} from={r.energy_yours ? 'yours' : 'file'} /> },
  { id: 'length', title: t('library.time_col'), figure: true, cell: (r) => formatDuration(r.length) },
  { id: 'format', title: t('library.file_col'), cell: (r) => r.format },
]
