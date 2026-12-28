import { t, type TextCode } from '../texts'
import { Icon, type IconName } from './Icon'
import { Keycap } from './Keycap'

export interface Link {
  href: string
  title: TextCode
  icon: IconName
  keycap?: string
  on?: boolean
  /** Something waiting, as a number on the row. */
  badge?: number
}

interface Props {
  /** 58 px inside a set, 212 px otherwise. */
  narrow?: boolean
  links: Link[]
  foot: Link[]
  /** A running job, one line at the very foot. */
  job?: { text: string; detail?: string; href: string } | null
  onFind: () => void
}

function Row({ link, narrow }: { link: Link; narrow: boolean }) {
  return (
    <a href={link.href} class={link.on ? 'on' : ''} aria-current={link.on ? 'page' : undefined} title={narrow ? t(link.title) : undefined} aria-label={narrow ? t(link.title) : undefined}>
      <Icon name={link.icon} />
      <span class="label">{t(link.title)}</span>
      {!!link.badge && <em class="badge">{link.badge}</em>}
      {link.keycap && <Keycap name={link.keycap} />}
    </a>
  )
}

export function Sidebar({ narrow = false, links, foot, job, onFind }: Props) {
  return (
    <nav class={narrow ? 'sidebar narrow' : 'sidebar'} aria-label={t('app.name')}>
      <a class="brand" href="#/library">{t(narrow ? 'app.initial' : 'app.name')}</a>
      <button type="button" class="find-button" onClick={onFind} aria-label={t('find.title')}>
        <span class="label">{t('find.title')}</span>
        <Keycap name="⌘K" />
      </button>
      <div class="places">
        {links.map((link) => <Row key={link.href} link={link} narrow={narrow} />)}
        <h4>{t('sidebar.collections')}</h4>
        <p class="empty">{t('sidebar.none')}</p>
        <h4>{t('sidebar.sets')}</h4>
        <p class="empty">{t('sidebar.none')}</p>
      </div>
      <div class="foot">{foot.map((link) => <Row key={link.href} link={link} narrow={narrow} />)}</div>
      {job && (
        <a class="job" href={job.href} title={job.text}>
          <span class="label" role="status">{job.text}</span>
          {job.detail && <small class="label">{job.detail}</small>}
        </a>
      )}
    </nav>
  )
}
