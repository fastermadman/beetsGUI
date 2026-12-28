import { useState } from 'preact/hooks'

/** A record's picture; a blank sleeve with its first letter when there is none. */
export function Cover({ albumId, title, size }: { albumId: number | null; title: string; size: 200 | 600 }) {
  const [missing, setMissing] = useState(false)
  return (
    <span class="cover">
      {albumId === null || missing
        ? <span aria-hidden="true">{title.slice(0, 1).toUpperCase()}</span>
        : <img src={`/art/${albumId}?size=${size}`} alt="" loading="lazy" onError={() => setMissing(true)} />}
    </span>
  )
}
