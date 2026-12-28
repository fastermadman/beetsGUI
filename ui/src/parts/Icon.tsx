import { Activity, Compass, Download, FolderDown, Headphones, History, Library, Settings2, Share, Wrench } from 'lucide-preact'

// The one door to Lucide (ISC), so a screen never imports icons itself.
const ICONS = {
  add: FolderDown,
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
