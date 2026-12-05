// What the booklet reader (vision model) read, unedited: the personal page and every row as it
// came back from /api/read-booklet, before the pharmacist confirmed or corrected anything.
// Read-only; it shows what is already in memory and keeps nothing (CLAUDE.md rule 5).
// Name and address never reach the browser (reader/booklet_map.py), so they cannot appear here.
import { useState } from 'react'
import type { BookletPerson } from '../api/contracts'
import { formatDate } from '../i18n'
import { MIN_READ_CONFIDENCE } from '../lib/constants'
import type { BookletRow, T } from '../types'
import { hasPositions } from '../lib/bookletLayout'
import { BookletView } from './BookletView'

const pct = (c: number | undefined) => Math.round((c ?? 1) * 100)

export function ReaderOutput({ T, rows, person }: { T: T; rows: BookletRow[]; person: BookletPerson | null }) {
  const [open, setOpen] = useState(false)
  const positioned = hasPositions(rows.map((r) => r.original ?? r.entry))
  const [view, setView] = useState<'booklet' | 'table'>('booklet')
  const asBooklet = positioned && view === 'booklet'
  if (!rows.length && !person) return null
  return (
    <div className="reader-output">
      <button type="button" className="link" aria-expanded={open} aria-controls="reader-output-panel" onClick={() => setOpen(!open)}>
        {T(open ? 'reader_output_hide' : 'reader_output_show')}
      </button>
      {open && (
        <div id="reader-output-panel" className="reader-output-panel">
          <p className="hint">{T('reader_output_hint')}</p>
          <h4>{T('reader_output_person')}</h4>
          {person ? (
            <table className="reader-table">
              <thead><tr>
                <th>{T('reader_output_seen')}</th><th>{T('reader_output_birth')}</th>
                <th>{T('reader_output_sex')}</th><th>{T('reader_output_conf')}</th><th>{T('reader_output_flags')}</th>
              </tr></thead>
              <tbody><tr className={pct(person.confidence) < MIN_READ_CONFIDENCE * 100 ? 'low' : ''}>
                <td><q>{person.raw_text ?? '–'}</q></td>
                <td>{person.birth_date ? formatDate(person.birth_date) : '–'}</td>
                <td>{person.sex ? T(`sex_${person.sex}`) : '–'}</td>
                <td>{pct(person.confidence ?? 0)} %</td>
                <td>{(person.flags ?? []).map((f) => <code key={f}>{f}</code>)}</td>
              </tr></tbody>
            </table>
          ) : <p className="hint">{T('reader_output_no_person')}</p>}
          <div className="reader-rows-head">
            <h4>{T('reader_output_rows', { count: rows.length })}</h4>
            {positioned && (
              <div className="segmented" role="group" aria-label={T('reader_view')}>
                {(['booklet', 'table'] as const).map((v) => (
                  <button key={v} type="button" className={v === view ? 'active' : ''} aria-pressed={v === view}
                    onClick={() => setView(v)}>{T(`reader_view_${v}`)}</button>
                ))}
              </div>
            )}
          </div>
          {asBooklet && <p className="hint">{T('reader_booklet_hint')}</p>}
          {asBooklet ? <BookletView T={T} rows={rows} /> : (
          <div className="reader-scroll">
            <table className="reader-table">
              <thead><tr>
                <th>#</th><th>{T('reader_output_seen')}</th><th>{T('col_vaccine')}</th><th>{T('reader_output_code')}</th>
                <th>{T('reader_output_product')}</th><th>{T('reader_output_date')}</th><th>{T('reader_output_dose')}</th>
                <th>{T('reader_output_conf')}</th><th>{T('reader_output_flags')}</th>
              </tr></thead>
              <tbody>
                {rows.map((r, i) => {
                  const e = r.original ?? r.entry // the reader's values, even after a hand correction
                  return (
                    <tr key={i} className={pct(e.confidence) < MIN_READ_CONFIDENCE * 100 ? 'low' : ''}>
                      <td>{i + 1}</td>
                      <td><q>{e.raw_text ?? '–'}</q></td>
                      <td>{e.vaccine ? T(`vaccine_${e.vaccine}`) : T('booklet_unidentified')}</td>
                      <td>{e.vaccine_code ?? '–'}</td>
                      <td>{e.product ?? '–'}</td>
                      <td>{e.date ? formatDate(e.date) : '–'}</td>
                      <td>{e.dose_no ?? '–'}</td>
                      <td>{pct(e.confidence)} %</td>
                      <td>{(e.flags ?? []).map((f) => <code key={f}>{f}</code>)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          )}
        </div>
      )}
    </div>
  )
}
