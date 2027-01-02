import { Activity, Compass, Download, FolderDown, Headphones, History, Library, Pause, Play, Settings2, Share, Wrench } from 'lucide-preact'

// The one door to Lucide (ISC), so a screen never imports icons itself.
const ICONS = {
  add: FolderDown,
  play: Play,
  pause: Pause,
  library: Library,
  listen: Headphones,
  health: Activity,
  history: History,
  export: Share,
  prefs: Settings2,
  tools: Wrench,
  needs: Download,
  new: Compass,
}

export type IconName = keyof typeof ICONS

export function Icon({ name }: { name: IconName }) {
  const Drawing = ICONS[name]
  return <Drawing class="icon" aria-hidden="true" />
}
