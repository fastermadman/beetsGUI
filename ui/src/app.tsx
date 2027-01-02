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
import { go, kept, match, ROUTES, where, type Where } from './router'
import { t } from './texts'
import { adding, AddSheet, droppedAnywhere } from './views/AddMusic'
import { Inbox } from './views/Inbox'
import { Library } from './views/Library'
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

const SIDE = ['/library', '/inbox']

function View({ at }: { at: Where }) {
  if (at.path === '/parts') return <PartsPage />
  if (at.path === '/library') return <Library />
  if (at.path === '/inbox') return <Inbox />
  return <div class="view"><Prefs /></div>
}

function Shell() {
  const at = where.value
  const links: Link[] = ROUTES.filter((r) => SIDE.includes(r.path)).map((r) => ({
    href: `#${r.path}`, title: r.title, icon: r.icon!, on: at.path === r.path,
    badge: r.path === '/inbox' ? waiting.value : undefined,
  }))
  const foot: Link[] = [
    { href: '#/settings', title: 'place.settings', icon: 'prefs', keycap: keycap('mod+,'), on: at.path === '/settings' },
  ]
  const running = job.value
  const line = running && {
    text: running.waiting ? t('job.waiting') : t('job.running', { job: jobName(running.kind) }),
    detail: running.queued ? t('job.queued', { count: running.queued }) : undefined,
    // An import's questions are in the Inbox. Other jobs, and an import that
    // waits in the old page's own way, are still followed there.
    href: running.kind === 'import' && !running.waiting ? '#/inbox' : '/old',
  }
  return (
    <div class="shell">
      <Sidebar links={links} foot={foot} job={line} onFind={() => (finding.value = true)} />
      <div class="stage">
        {missingPath.value !== null && <Banner title={t('drive.missing')} detail={missingPath.value} onRetry={checkDrive} />}
        <main>
          {kept.value.map((path) => (
            <div key={path} data-kept={path} hidden={path !== at.path}><View at={match(path)} /></div>
          ))}
          {!at.route.keep && <View key={at.path} at={at} />}
        </main>
        {adding.value && <AddSheet />}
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
            items={[...actions().filter((a) => a.found).map((a) => ({ id: a.id, label: a.label, keycap: a.key && keycap(a.key), typed: a.typed, run: a.run })), ...found()]}
            onClose={() => (finding.value = false)}
          />
        )}
      </div>
    </>
  )
}
