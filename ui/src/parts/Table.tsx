// A long list that draws only the rows on screen. All rows are one height.
import type { ComponentChildren } from 'preact'
import { useLayoutEffect, useRef, useState } from 'preact/hooks'

export interface TableColumn<Row, Id extends string = string> {
  id: Id
  title: string
  cell: (row: Row) => ComponentChildren
  /** Figures line up on the right. */
  figure?: boolean
}

interface Props<Row, Id extends string> {
  label: string
  columns: TableColumn<Row, Id>[]
  rows: Row[]
  rowId: (row: Row) => number
  current: number | null
  sort: { by: Id; down: boolean }
  onSort: (by: Id) => void
  onPick: (id: number) => void
  /** A double click on a row. */
  onOpen?: (id: number) => void
}

const AROUND = 6 // rows drawn above and below what is seen

export function Table<Row, Id extends string>({ label, columns, rows, rowId, current, sort, onSort, onPick, onOpen }: Props<Row, Id>) {
  const scroller = useRef<HTMLDivElement>(null)
  const top = useRef(0)
  const [view, setView] = useState({ top: 0, height: 0, row: 36 })

  const measure = () => {
    const box = scroller.current
    // A hidden list has no height; keep what it had, to come back to.
    if (!box?.clientHeight) return
    top.current = box.scrollTop
    const row = parseFloat(getComputedStyle(box).getPropertyValue('--height-row'))
    setView({ top: box.scrollTop, height: box.clientHeight, row })
  }

  useLayoutEffect(() => {
    const box = scroller.current!
    const watch = new ResizeObserver(() => {
      if (box.clientHeight) box.scrollTop = top.current
      measure()
    })
    watch.observe(box)
    return () => watch.disconnect()
  }, [])

  // The current row is kept in sight when it moves, by key or by sorting.
  useLayoutEffect(() => {
    const box = scroller.current!
    const at = rows.findIndex((r) => rowId(r) === current)
    if (at < 0 || !box.clientHeight) return
    const y = at * view.row
    if (y < box.scrollTop) box.scrollTop = y
    else if (y + view.row > box.scrollTop + box.clientHeight) box.scrollTop = y + view.row - box.clientHeight
    measure()
  }, [current, sort.by, sort.down])

  const first = Math.max(0, Math.min(rows.length, Math.floor(view.top / view.row)) - AROUND)
  const seen = rows.slice(first, first + Math.ceil(view.height / view.row) + 2 * AROUND)
  const cell = (c: TableColumn<Row, Id>, content: ComponentChildren, role: 'columnheader' | 'gridcell') =>
    <span key={c.id} role={role} class={`cell col-${c.id}${c.figure ? ' figure' : ''}`}>{content}</span>

  return (
    <div class="table" role="grid" aria-label={label} aria-rowcount={rows.length + 1}>
      <div class="table-head" role="row">
        {columns.map((c) => cell(c, (
          <button type="button" onClick={() => onSort(c.id)}>
            {c.title}{sort.by === c.id && (sort.down ? ' ↓' : ' ↑')}
          </button>
        ), 'columnheader'))}
      </div>
      <div class="table-body" ref={scroller} onScroll={measure} tabIndex={0}>
        <div class="table-space" style={{ height: `${rows.length * view.row}px` }}>
          {seen.map((row, i) => (
            <div
              key={rowId(row)} role="row" aria-selected={rowId(row) === current}
              class={rowId(row) === current ? 'table-row current' : 'table-row'}
              style={{ top: `${(first + i) * view.row}px` }} onClick={() => onPick(rowId(row))}
              onDblClick={() => onOpen?.(rowId(row))}
            >
              {columns.map((c) => cell(c, c.cell(row), 'gridcell'))}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
