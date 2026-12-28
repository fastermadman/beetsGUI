// One question at a time, never in the way of the import that asked it.
import { useEffect } from 'preact/hooks'
import '../add.css'
import { items, trouble, watchImports, type Candidate, type Copy, type Parked } from '../importing'
import { answer, candidate, confirming, current, give, primary, releaseId, searching, show } from '../needs'
import { Button } from '../parts/Button'
import { Field } from '../parts/Field'
import { Keycap } from '../parts/Keycap'
import { Sheet } from '../parts/Sheet'
import { go } from '../router'
import { lookup, t } from '../texts'

const name = (item: Parked) => String(item.values.album ?? item.paths[0] ?? '')

function why(item: Parked): string {
  if (item.answered) return t('needs.answered')
  if (item.state === 'failed') return t('needs.not_added')
  if (item.question?.kind === 'duplicate') return t('needs.two_copies')
  const count = item.question?.candidates?.length ?? 0
  return count ? t('needs.releases', { count }) : t('needs.no_match')
}

/** beets' own line that tells releases apart, without the values it lacks. */
const about = (c: Candidate) =>
  (c.disambiguation ? c.disambiguation.split(', ') : [c.year, c.country, c.media, c.label])
    .filter((v, i, all) => v && v !== 'None' && all.indexOf(v) === i).join(', ')

/** Only what differs, as yours and becomes. */
function Diff({ item, to }: { item: Parked; to: Candidate }) {
  const now = item.question!.current!
  const rows: [string, string, string][] = []
  if (now.artist !== to.artist) rows.push([t('needs.artist'), now.artist, to.artist])
  const record = now.album ?? now.title ?? ''
  if (record !== to.title) rows.push([t('needs.record'), record, to.title])
  to.tracks.forEach((track, i) => {
    const before = track.current_artist === track.new_artist ? track.current : `${track.current_artist} – ${track.current}`
    const after = track.current_artist === track.new_artist ? track.new : `${track.new_artist} – ${track.new}`
    if (before !== after) rows.push([String(i + 1), before, after])
  })
  return (
    <>
      {rows.length ? (
        <div class="diff">
          <span /><span>{t('needs.yours')}</span><span>{t('needs.becomes')}</span>
          {rows.map(([label, before, after]) => <><span>{label}</span><span>{before}</span><b>{after}</b></>)}
        </div>
      ) : <p>{t('needs.same')}</p>}
      {!!to.extra_items?.length && <p>{t('needs.extra_items', { count: to.extra_items.length })}</p>}
      {!!to.extra_tracks?.length && <p>{t('needs.extra_tracks', { count: to.extra_tracks.length })}</p>}
    </>
  )
}

function CopyBox({ title, copy }: { title: string; copy: Copy }) {
  return (
    <div class="box">
      <h2>{title}</h2>
      <b>{copy.artist} – {copy.name}</b>
      <span>
        {[
          copy.format,
          copy.bitdepth && t('needs.bitdepth', { bitdepth: String(copy.bitdepth), khz: String((copy.samplerate ?? 0) / 1000) }),
          copy.bitrate && t('needs.bitrate', { kbps: String(Math.round(copy.bitrate / 1000)) }),
          t('add.row_files', { count: copy.tracks }),
        ].filter(Boolean).join(', ')}
      </span>
      {copy.track_titles && <ul class="lines">{copy.track_titles.map((title) => <li>{title}</li>)}</ul>}
    </div>
  )
}

// Choice, text and key; the filled one is what Enter does.
const BUTTONS = [
  ['apply', 'needs.use', '↵'],
  ['asis', 'needs.asis', 'A'],
  ['keep', 'needs.keep_both', 'A'],
  ['remove', 'needs.replace', ''],
  ['merge', 'needs.merge', ''],
  ['tracks', 'needs.tracks', ''],
  ['albums', 'needs.albums', ''],
  ['retry', 'needs.retry', ''],
  ['skip', 'needs.skip', 'S'],
] as const

function Question({ item }: { item: Parked }) {
  const q = item.question
  const duplicate = q?.kind === 'duplicate'
  const chosen = q?.candidates?.[candidate.value]
  const main = primary(item)
  const title = duplicate ? 'needs.have' : item.state === 'failed' || !q ? 'needs.trouble' : 'needs.which'
  return (
    <div class="question">
      <h1>{t(title, { album: name(item) })}</h1>
      <p>{lookup(item.code, item.values)} {t('add.row_files', { count: item.files })}</p>
      {duplicate && (
        <div class="copies">
          {q.new && <CopyBox title={t('needs.new')} copy={q.new} />}
          {q.existing?.map((copy) => <CopyBox title={t('needs.existing')} copy={copy} />)}
        </div>
      )}
      {!!q?.candidates?.length && !duplicate && (
        <div class="cands">
          {q.candidates.slice(0, 9).map((c, i) => (
            <button type="button" key={i} data-pick class={i === candidate.value ? 'on' : ''}
              aria-pressed={i === candidate.value} onClick={() => (candidate.value = i)}>
              <b><Keycap name={String(i + 1)} /> {c.artist} – {c.title}</b>
              <small>{about(c)}</small>
              <small>{t('needs.alike', { similarity: c.similarity })}</small>
            </button>
          ))}
        </div>
      )}
      {chosen && !duplicate && <Diff item={item} to={chosen} />}
      {!item.answered && (
        <div class="row">
          {BUTTONS.filter(([choice]) => item.choices.includes(choice) && !(duplicate && choice === 'skip')).map(([choice, text, key]) => (
            <Button key={choice} kind={choice === main ? 'primary' : 'plain'} keycap={choice === main ? '↵' : key || undefined}
              onClick={() => give(item, choice)}>{t(text)}</Button>
          ))}
          {duplicate && item.choices.includes('skip') && (
            <Button kind={main === 'skip' ? 'primary' : 'plain'} keycap={main === 'skip' ? '↵' : 'S'}
              onClick={() => give(item, 'skip')}>{t('needs.keep_mine')}</Button>
          )}
          {item.choices.includes('id') && (
            <Button on={searching.value} onClick={() => (searching.value = !searching.value)}>{t('needs.search')}</Button>
          )}
        </div>
      )}
      {searching.value && !item.answered && (
        <form onSubmit={(e) => { e.preventDefault(); if (releaseId.value.trim()) void answer(item, 'id', { id: releaseId.value.trim() }) }}>
          <Field label={t('needs.id')} value={releaseId.value} onValue={(v) => (releaseId.value = v)} />
        </form>
      )}
      {confirming.value && (
        <div class="foot-sheet">
          <Sheet title={t('needs.replace_title')} onClose={() => (confirming.value = false)}
            actions={
              <>
                <Button kind="primary" onClick={() => void answer(item, 'remove')}>{t('needs.replace')}</Button>
                <Button onClick={() => (confirming.value = false)}>{t('needs.cancel')}</Button>
              </>
            }>
            <p>{t('needs.replace_body')}</p>
          </Sheet>
        </div>
      )}
    </div>
  )
}

export function NeedsYou() {
  useEffect(() => {
    show(null)
    return watchImports()
  }, [])
  const list = items.value
  const item = current.value
  const left = list?.filter((i) => !i.answered).length ?? 0
  return (
    <div class="needs">
      <header class="bar">
        <Button kind="quiet" onClick={() => go('/add')}>{t('place.add')}</Button>
        <h1>{t('place.needs')}</h1>
        {left > 0 && <span class="count">{t('needs.left', { count: left })}</span>}
      </header>
      {trouble.value && <p class="strip" role="alert">{t('add.error', { why: trouble.value })}</p>}
      {item ? (
        <div class="needs-body">
          <nav aria-label={t('place.needs')}>
            {list!.map((i) => (
              <button type="button" key={i.id} class={`${i.id === item.id ? 'on' : ''}${i.answered ? ' done' : ''}`} onClick={() => show(i.id)}>
                <b>{name(i)}</b>
                <small>{why(i)}</small>
              </button>
            ))}
          </nav>
          <Question item={item} />
        </div>
      ) : list && (
        <div class="view">
          <h2>{t('needs.none')}</h2>
          <Button kind="primary" onClick={() => go('/library')}>{t('place.library')}</Button>
        </div>
      )}
    </div>
  )
}
