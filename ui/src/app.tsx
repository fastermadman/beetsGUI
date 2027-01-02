import { useEffect } from 'preact/hooks'
import { actions, finding, keycap, listen } from './actions'
import { checkDrive, missingPath, watchDrive } from './drive'
import { audio, explain, play, playing, playNext, playProblem, wave } from './player'
import { waiting } from './importing'
import { job, jobName, watchJobs } from './job'
import { said, undo } from './message'
import { Banner } from './parts/Banner'
import { Find } from './parts/Find'
import { Message } from './parts/Message'
import { Player } from './parts/Player'
import { PartsPage } from './parts/PartsPage'
import { Sidebar, type Link } from './parts/Sidebar'
import { clearFocus, load, tracks } from './library'
import { go, inSet, kept, match, ROUTES, where, type Where } from './router'
import { t } from './texts'
import { AddMusic, droppedAnywhere } from './views/AddMusic'
import { Library } from './views/Library'
import { NeedsYou } from './views/NeedsYou'
import { Placeholder } from './views/Placeholder'
import { Prefs } from './views/Prefs'

listen()

// Files dropped anywhere are added. Without this the window would open the file
// in place of the app.
const files = (event: DragEvent) => !!event.dataTransfer?.types.includes('Files')
addEventListener('dragover', (event) => files(event) && event.preventDefault())
addEventListener('drop', (event) => {
  if (!files(event)) return
  event.preventDefault()
  droppedAnywhere()
})

const SIDE = ['/add', '/library', '/listen', '/health', '/history', '/export']

function View({ at }: { at: Where }) {
  if (at.route?.path === '/parts') return <PartsPage />
  if (at.route?.path === '/library') return <Library />
  if (at.route?.path === '/add') return <AddMusic />
  if (at.route?.path === '/needs') return <NeedsYou />
  return <div class="view">{at.route?.path === '/prefs' ? <Prefs /> : <Placeholder at={at} />}</div>
}

function Shell() {
  const at = where.value
  const links: Link[] = ROUTES.filter((r) => SIDE.includes(r.path)).map((r) => ({
    href: `#${r.path}`, title: r.title, icon: r.icon!, on: at.path === r.path || (r.path === '/add' && at.path === '/needs'),
    badge: r.path === '/add' ? waiting.value : undefined,
  }))
  const foot: Link[] = [
    { href: '/old', title: 'place.old', icon: 'tools' },
    { href: '#/prefs', title: 'place.prefs', icon: 'prefs', keycap: keycap('mod+,'), on: at.path === '/prefs' },
  ]
  const running = job.value
  const line = running && {
    text: running.waiting ? t('job.waiting') : t('job.running', { job: jobName(running.kind) }),
    detail: running.queued ? t('job.queued', { count: running.queued }) : undefined,
    // Aborting and answering still happen on the old page.
    href: '/old',
  }
  return (
    <div class="shell">
      <Sidebar narrow={inSet.value} links={links} foot={foot} job={line} onFind={() => (finding.value = true)} />
      <div class="stage">
        {missingPath.value !== null && <Banner title={t('drive.missing')} detail={missingPath.value} onRetry={checkDrive} />}
        <main>
          {kept.value.map((path) => (
            <div key={path} data-kept={path} hidden={path !== at.path}><View at={match(path)} /></div>
          ))}
          {!at.route?.keep && <View key={at.path} at={at} />}
        </main>
        {playing.value && (
          <Player title={playing.value.title} artist={playing.value.artist} albumId={playing.value.album_id}
            length={playing.value.length} wave={wave.value} src={`/stream/${playing.value.id}`}
            problem={playProblem.value} audioRef={audio} onEnded={playNext} onError={explain} />
        )}
      </div>
    </div>
  )
}

/** Find also finds music: once something is typed, the tracks that match. */
const found = () => (tracks.value ?? []).map((track) => ({
  id: `track${track.id}`, label: `${track.artist} – ${track.title}`, typed: true,
  words: `${track.artist} ${track.title} ${track.album}`,
  run: () => { clearFocus(); go('/library'); play(track.id, tracks.value!) },
}))

export function App() {
  useEffect(watchJobs, [])
  useEffect(watchDrive, [])
  useEffect(() => { if (finding.value) void load() }, [finding.value])
  return (
    <>
      <Shell />
      <div class="layer">
        {said.value && <Message text={said.value.text} onUndo={said.value.undo && undo} />}
        {finding.value && (
          <Find
            items={[...actions().filter((a) => a.found).map((a) => ({ id: a.id, label: a.label, keycap: a.key && keycap(a.key), run: a.run })), ...found()]}
            onClose={() => (finding.value = false)}
          />
        )}
      </div>
    </>
  )
}
