// "As in the booklet": the reader's rows laid out like the paper booklet (photo = spread,
// left and right page, printed section, rows from the top), so the pharmacist can compare
// with the physical booklet line by line. Shows the reader's own values (before any hand
// correction); no photos are kept or shown. Layout: lib/bookletLayout.ts.
import { formatDate } from '../i18n'
import { needsConfirmation } from '../demo'
import { layoutBooklet } from '../lib/bookletLayout'
import type { LaidPage } from '../lib/bookletLayout'
import type { BookletRow, T } from '../types'

function Row({ T, r }: { T: T; r: BookletRow }) {
  const e = r.original ?? r.entry
  const low = needsConfirmation(e) // same rule as the booklet check: the reader doubts this row
  return (
    <div className={`bv-entry${low ? ' low' : ''}`}>
      <span className="bv-date">{e.date ? formatDate(e.date) : <span className="muted">{T('reader_no_date')}</span>}</span>
      <span className="bv-what">
        <strong>{e.vaccine ? T(`vaccine_${e.vaccine}`) : T('booklet_unidentified')}</strong>
        {e.vaccine_code ? <span className="muted"> · {e.vaccine_code}</span> : null}
        {e.dose_no ? <span className="muted"> · {T('booklet_dose', { n: e.dose_no })}</span> : null}
        {e.product ? <span className="bv-product">{e.product}</span> : null}
      </span>
      <span className="bv-meta">
        {e.raw_text && <q>{e.raw_text}</q>}
        <span className="muted">{T('booklet_confidence', { pct: Math.round((e.confidence ?? 1) * 100) })}</span>
        {r.original && <span className="tag ok">{T('booklet_edited')}</span>}
      </span>
    </div>
  )
}

function Page({ T, page, rows }: { T: T; page: LaidPage; rows: BookletRow[] }) {
  return (
    <section className="bv-page" aria-label={T(`reader_page_${page.side}`, { page: page.page })}>
      <header>
        <span className="bv-heading">{page.section ? T(`booklet_section_${page.section}`) : ' '}</span>
        <span className="muted">{T(`reader_page_${page.side}`, { page: page.page })}</span>
      </header>
      {page.rows.length === 0 ? <p className="hint">{T('reader_page_empty')}</p> : (
        <ol>
          {page.rows.map((line) => (
            <li key={line.row} className={line.items.length ? undefined : 'gap'}>
              <span className="bv-n" aria-label={T('reader_row', { n: line.row })}>{line.row}</span>
              <div>
                {line.items.length
                  ? line.items.map((i) => <Row key={i} T={T} r={rows[i]} />)
                  : <span className="muted">{T('reader_row_gap')}</span>}
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

export function BookletView({ T, rows }: { T: T; rows: BookletRow[] }) {
  const layout = layoutBooklet(rows.map((r) => r.original ?? r.entry))
  return (
    <div className="booklet-view">
      {layout.spreads.map((s) => (
        <figure key={s.photo} className="bv-spread">
          <figcaption>{T('reader_spread', { n: s.photo + 1, left: s.pages[0].page, right: s.pages[1].page })}</figcaption>
          <div className="bv-pages">
            {s.pages.map((p) => <Page key={p.page} T={T} page={p} rows={rows} />)}
          </div>
        </figure>
      ))}
      {layout.unplaced.length > 0 && (
        <section className="bv-unplaced">
          <h4>{T('reader_unplaced', { count: layout.unplaced.length })}</h4>
          {layout.unplaced.map((i) => <Row key={i} T={T} r={rows[i]} />)}
        </section>
      )}
    </div>
  )
}
