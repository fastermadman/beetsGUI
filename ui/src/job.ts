// The running job, for the line at the foot of the sidebar. /jobs/current says
// what is running; the job's events say when something changes.
import { signal } from '@preact/signals'
import { say } from './message'
import { lookup, t } from './texts'

export interface Job {
  id: string
  kind: string
  queued: number
  waiting: boolean
}

interface Current {
  id: string | null
  kind?: string
  decision?: unknown
  queued?: unknown[]
  last_finished?: { kind: string; aborted?: boolean }
}

const WHILE_RUNNING = 2000 // milliseconds
const WHILE_IDLE = 5000
const NO_ANSWER = 4000

export const job = signal<Job | null>(null)

export const jobName = (kind: string) => {
  const code = `jobkind.${kind}`
  const name = lookup(code)
  return name.startsWith(code) ? t('jobkind.other') : name
}

/** Ask at once, after starting something. */
export let checkJobs = () => {}

export function watchJobs() {
  let timer = 0
  let events: EventSource | null = null
  let following: string | null = null

  async function poll() {
    clearTimeout(timer)
    try {
      // Never wait for ever: in Chromium a request made as a job's stream closes
      // can get no answer, and the line would stand still. no-store keeps it from
      // waiting behind the same question from a page you have left.
      const now: Current = await (await fetch('/jobs/current', { cache: 'no-store', signal: AbortSignal.timeout(NO_ANSWER) })).json()
      if (following && following !== now.id && now.last_finished) {
        const { kind, aborted } = now.last_finished
        say(t(aborted ? 'job.stopped' : 'job.finished', { job: jobName(kind) }))
      }
      follow(now.id)
      job.value = now.id
        ? { id: now.id, kind: now.kind ?? '', queued: now.queued?.length ?? 0, waiting: !!now.decision }
        : null
    } catch (error) {
      // Too slow: keep what we knew and ask again. Server away: say nothing
      // that may be untrue.
      if (!(error instanceof DOMException && error.name === 'TimeoutError')) {
        follow(null)
        job.value = null
      }
    }
    clearTimeout(timer)
    if (!document.hidden) timer = window.setTimeout(poll, job.value ? WHILE_RUNNING : WHILE_IDLE)
  }

  function follow(id: string | null) {
    if (id === following) return
    events?.close()
    following = id
    events = id ? new EventSource(`/jobs/${id}/events`) : null
    if (events) {
      events.onmessage = (event) => {
        const { type } = JSON.parse(event.data)
        if (type === 'done' || type === 'decision') void poll()
        if (type === 'done') events?.close()
      }
    }
  }

  // Nobody to tell while the window is out of sight, so it stops asking.
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) void poll()
  })

  checkJobs = () => void poll()
  void poll()
}
