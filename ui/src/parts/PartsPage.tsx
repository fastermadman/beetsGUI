import type { ComponentChildren } from 'preact'
import type { Waveform as WaveformData } from '../draw/waveform'
import { CAMELOT as KEYS, keyName, notation } from '../keys'
import { longer, t } from '../texts'
import { choose, theme } from '../theme'
import { Banner } from './Banner'
import { Button } from './Button'
import { Chip } from './Chip'
import { Cover } from './Cover'
import { Energy } from './Energy'
import { Field } from './Field'
import { Find } from './Find'
import { Icon } from './Icon'
import { Keycap } from './Keycap'
import { KeyLabel } from './KeyLabel'
import { Message } from './Message'
import { Player } from './Player'
import { Popover } from './Popover'
import { Sheet } from './Sheet'
import { Sidebar, type Link } from './Sidebar'
import { Table } from './Table'
import { Wheel } from './Wheel'
import { Waveform } from './Waveform'

// A made-up track: a kick on every beat, hats between, and a break in the middle.
const SAMPLE: WaveformData = {
  sampleRate: 44100,
  frames: 44100 * 8,
  mp3Case: 0,
  columns: 1000,
  data: new Uint8Array(Array.from({ length: 1000 }, (_, i) => {
    const beat = (i % 25) / 25
    const quiet = i > 450 && i < 600
    const low = quiet ? 20 : 230 * (1 - beat) ** 2 + 20
    const mid = 90 + 50 * Math.sin(i / 37)
    const high = beat > 0.45 && beat < 0.65 ? 190 : 50
    return [low, mid, high, Math.max(low, mid, high)]
  }).flat()),
}

// data-part names the file in parts/, so test_parts.py can tell that none is missing.
function Part({ name, children }: { name: string; children: ComponentChildren }) {
  return (
    <section data-part={name}>
      <h2>{name}</h2>
      <div class="row">{children}</div>
    </section>
  )
}

export function PartsPage() {
  const nothing = () => {}
  // Columns run 1 to 12 in whichever notation is shown.
  const keys = [...KEYS].sort((a, b) => parseInt(keyName(a, notation.value), 10) - parseInt(keyName(b, notation.value), 10))
  const links: Link[] = [
    { href: '#/add', title: 'place.add', icon: 'add', badge: 3 },
    { href: '#/library', title: 'place.library', icon: 'library', on: true },
  ]
  const foot: Link[] = [{ href: '#/prefs', title: 'place.prefs', icon: 'prefs', keycap: '⌘,' }]
  const job = { text: t('job.running', { job: t('jobkind.import') }), detail: t('job.queued', { count: 2 }), href: '#/parts' }
  return (
    <div class="view">
      <h1>{t('parts.title')}</h1>
      <div class="row">
        <Button on={theme.value === 'light'} onClick={() => choose(theme.value === 'light' ? 'dark' : 'light')}>
          {t('parts.light')}
        </Button>
        <Button on={longer.value} onClick={() => (longer.value = !longer.value)}>{t('parts.longer')}</Button>
        <Button on={notation.value === 'camelot'} onClick={() => (notation.value = notation.value === 'camelot' ? 'openkey' : 'camelot')}>
          {t('parts.camelot')}
        </Button>
      </div>
      <Part name="Button">
        <Button kind="primary" keycap="↵">{t('parts.sample.primary')}</Button>
        <Button>{t('parts.sample.plain')}</Button>
        <Button on>{t('parts.sample.on')}</Button>
        <Button kind="quiet">{t('parts.sample.quiet')}</Button>
        <Button disabled>{t('parts.sample.disabled')}</Button>
      </Part>
      <Part name="Chip">
        <Chip label={t('parts.sample.word')} onRemove={nothing} />
      </Part>
      <Part name="Keycap">
        <Keycap name="⌘K" />
        <Keycap name="E" />
      </Part>
      <Part name="Energy">
        <Energy level={4} />
        <Energy level={2} from="file" />
        <Energy level={null} />
      </Part>
      <Part name="Waveform">
        <Waveform wave={SAMPLE} size="large" />
        <Waveform wave={SAMPLE} />
        <Waveform wave={null} />
      </Part>
      <Part name="KeyLabel">
        <KeyLabel code="8A" />
        <KeyLabel code={null} />
        {/* Relative keys share a number: minor (A) above its major (B). */}
        <div class="pairs">
          {keys.map((code) => <KeyLabel key={code} code={code} coloured />)}
        </div>
      </Part>
      <Part name="Field">
        <Field label={t('library.search')} value="" keycap="/" onValue={nothing} />
        <Field type="number" label={t('library.from')} value="124" onValue={nothing} />
      </Part>
      <Part name="Table">
        <div class="sample-table">
          <Table label={t('library.list')} rows={['8A', null]} rowId={(r) => (r ? 1 : 2)} current={1} sort={{ by: 'title', down: false }}
            onSort={nothing} onPick={nothing}
            columns={[{ id: 'title', title: t('library.title_col'), cell: () => t('parts.sample.word') }, { id: 'key', title: t('library.key_col'), cell: (r) => <KeyLabel code={r} /> }]} />
        </div>
      </Part>
      <Part name="Wheel">
        <Wheel counts={new Map([['8A', 12], ['9B', 3], ['none', 4]])} chosen={new Set(['8A'])} none="none" onToggle={nothing} />
      </Part>
      <Part name="Icon">
        <Icon name="add" />
        <Icon name="library" />
      </Part>
      <Part name="Sidebar">
        <Sidebar links={links} foot={foot} job={job} onFind={nothing} />
        <Sidebar narrow links={links} foot={foot} job={job} onFind={nothing} />
      </Part>
      <Part name="Find">
        <Find items={[{ id: 'a', label: t('place.library'), run: nothing }, { id: 'b', label: t('place.prefs'), keycap: '⌘,', run: nothing }]} onClose={nothing} />
      </Part>
      <Part name="Banner">
        <Banner title={t('drive.missing')} detail={t('parts.sample.path')} onRetry={nothing} />
      </Part>
      <Part name="Player">
        <Player title={t('parts.sample.message')} artist={t('app.name')} albumId={null} length={240} wave={SAMPLE} src="" />
      </Part>
      <Part name="Cover">
        <div class="sample-cover"><Cover albumId={null} title={t('app.name')} size={200} /></div>
      </Part>
      <Part name="Message">
        <Message text={t('parts.sample.message')} onUndo={nothing} />
      </Part>
      <Part name="Popover">
        <Popover>
          <p>{t('parts.sample.message')}</p>
          <Button kind="quiet">{t('parts.sample.quiet')}</Button>
        </Popover>
      </Part>
      <Part name="Sheet">
        <Sheet title={t('parts.sample.plain')} actions={<><Button kind="primary">{t('parts.sample.primary')}</Button><Button>{t('parts.sample.quiet')}</Button></>}>
          <p>{t('parts.sample.message')}</p>
        </Sheet>
      </Part>
    </div>
  )
}
