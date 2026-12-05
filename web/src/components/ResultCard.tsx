import type { Citation, HistoryEntry, Text, VaccineAnswer } from '../api/contracts'
import { formatDate } from '../i18n'
import { MIN_READ_CONFIDENCE } from '../lib/constants'
import { TODAY, type Light } from '../lib/light'
import type { T } from '../types'

interface Props {
  T: T
  answer: VaccineAnswer
  light: Light
  history: HistoryEntry[] // this vaccine's booklet entries the pharmacist kept
  figure: number // figure number for the dose timeline
  open: boolean
  onToggle: () => void
  onPatient: (() => void) | null
  onReminder: (() => void) | null
}

/** Same template, different vaccine: one line ("together with flu, COVID-19 and dT: …") instead of one each. */
function mergeReasons(reasons: Text[], T: T): Text[] {
  const out: Text[] = []
  const byTemplate = new Map<string, Text>()
  for (const r of reasons) {
    const other = r.params?.other
    const seen = byTemplate.get(r.template)
    if (typeof other === 'string' && seen) {
      seen.params = { ...seen.params, other: `${String(seen.params?.other)}, ${T(`vaccine_${other}`)}` }
      continue
    }
    const copy: Text = typeof other === 'string' ? { ...r, params: { ...r.params, other: T(`vaccine_${other}`) } } : r
    if (typeof other === 'string') byTemplate.set(r.template, copy)
    out.push(copy)
  }
  return out
}

// One row per vaccine: status dot, what is due, may this pharmacy give it, OKP.
// The row opens to the reasons, the dose timeline, the calculation and the sources.
export function ResultCard({ T, answer: a, light, history, figure, open, onToggle, onPatient, onReminder }: Props) {
  const upcoming = a.next_date && a.next_date > TODAY ? a.next_date : null
  const reasons = mergeReasons(a.reasons ?? [], T)
  const id = `detail-${a.vaccine}`
  return (
    <article className={`result ${light}${open ? ' open' : ''}`}>
      <button type="button" className="vgrid" onClick={onToggle} aria-expanded={open} aria-controls={id}>
        <span className={`dot ${light}`} aria-hidden="true" />
        <span className="name">{T(`vaccine_${a.vaccine}`)}</span>
        <span className="rec">
          {T(`status_${a.status}`)}
          {upcoming && <span className="date">{formatDate(upcoming)}</span>}
          {a.missing_facts && a.missing_facts.length > 0 && <span className="warnline">{T('ui_missing')}: {a.missing_facts.map((f) => T(`fact_${f}`)).join(', ')}</span>}
        </span>
        <span className="here">
          {T(`light_${light}`)}
          {a.canton && a.canton.permission !== 'allowed' && <span className="warnline">{T(`canton_${a.canton.permission}`, { canton: a.canton.canton })}</span>}
          {a.canton?.low_confidence && <span className="warnline">{T('ui_low_confidence')}</span>}
        </span>
        <span className="okp">{a.coverage && a.coverage !== 'unknown' ? T(`coverage_${a.coverage}`) : '–'}</span>
        <span className="chev" aria-hidden="true">▶</span>
      </button>
      {open && (
        <div className="detail" id={id}>
          <span />
          <div>
            <h4>{T('why_title')}</h4>
            {reasons.map((r, i) => <p key={i} className="why">{T(r.template, r.params)}</p>)}
            <DoseTimeline T={T} history={history} next={a.next_date ?? null} figure={figure} vaccine={a.vaccine} />
            {a.calculation && a.calculation.length > 0 && (
              <div className="calc">
                <h4>{T('calc_title')}</h4>
                <ol>{a.calculation.map((c, i) => <li key={i}>{T(c.template, c.params)}</li>)}</ol>
              </div>
            )}
            {a.canton?.conflict_note && <p className="notice">{a.canton.conflict_note}</p>}
            {(onPatient || onReminder) && (
              <div className="actions">
                {onPatient && <button type="button" onClick={onPatient}>{T('patient_why')}</button>}
                {onReminder && <button type="button" onClick={onReminder}>{T('reminder_download')}</button>}
              </div>
            )}
          </div>
          <div>
            <h4>{T('sources')}</h4>
            <SourceList T={T} citations={[...(a.citations ?? []), ...(a.canton ? [a.canton.citation] : [])]} />
          </div>
        </div>
      )}
    </article>
  )
}

/** Verbatim passage, then a source tag (document · page), title and version. MOCK placeholders are shown as such. */
export function SourceList({ T, citations }: { T: T; citations: Citation[] }) {
  return (
    <ul className="sources">
      {citations.map((c, i) => {
        const mock = c.quote.startsWith('MOCK')
        return (
          <li key={i} className={mock ? 'mock-quote' : ''}>
            {mock ? <span>{c.quote}</span> : <q>{c.quote}</q>}
            <span className="cite">
              <span className="reftag">{c.doc_id}{c.page ? ` · ${T('page_short', { page: c.page })}` : ''}</span>
              {c.title ?? ''}
              {c.version ? ` · ${c.version}` : ''}
            </span>
          </li>
        )
      })}
    </ul>
  )
}

// ---- Dose timeline -----------------------------------------------------------
// Drawn only from what is already on screen: the booklet dates the pharmacist kept,
// today, and the engine's next_date. It shows the answer; it never computes one.

const DAY = 86_400_000
const toMs = (iso: string) => Date.parse(`${iso}T00:00:00Z`)

function DoseTimeline({ T, history, next, figure, vaccine }: { T: T; history: HistoryEntry[]; next: string | null; figure: number; vaccine: string }) {
  const doses = history.filter((h): h is HistoryEntry & { date: string } => Boolean(h.date)).sort((x, y) => x.date.localeCompare(y.date))
  const nextDate = next && next !== TODAY ? next : null
  if (doses.length === 0 && !nextDate) return null

  const points = [...doses.map((d) => toMs(d.date)), toMs(TODAY), ...(nextDate ? [toMs(nextDate)] : [])]
  const span = Math.max(Math.max(...points) - Math.min(...points), 120 * DAY)
  const lo = Math.min(...points) - span * 0.06
  const hi = Math.max(...points) + span * 0.06
  const x = (ms: number) => ((ms - lo) / (hi - lo)) * 100

  // Ticks: months for short spans, otherwise every 1, 5 or 10 years.
  const ticks: { at: number; label: string }[] = []
  const years = (hi - lo) / (365 * DAY)
  const start = new Date(lo)
  if (years <= 1.5) {
    const d = new Date(Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + 1, 1))
    for (; d.getTime() < hi; d.setUTCMonth(d.getUTCMonth() + 1)) {
      ticks.push({ at: d.getTime(), label: `${String(d.getUTCMonth() + 1).padStart(2, '0')}.${String(d.getUTCFullYear()).slice(2)}` })
    }
  } else {
    const step = years <= 6 ? 1 : years <= 30 ? 5 : 10
    for (let y = Math.ceil(start.getUTCFullYear() / step) * step; Date.UTC(y, 0, 1) < hi; y += step) {
      if (Date.UTC(y, 0, 1) > lo) ticks.push({ at: Date.UTC(y, 0, 1), label: String(y) })
    }
  }

  const label = (iso: string) => (years > 6 ? iso.slice(0, 4) : formatDate(iso).slice(0, 5))
  const unsure = (h: HistoryEntry) => (h.confidence ?? 1) < MIN_READ_CONFIDENCE && !h.confirmed
  return (
    <figure className="fig" aria-label={T('fig_timeline', { n: figure, vaccine: T(`vaccine_${vaccine}`) })}>
      <span className="figlabel">{T('fig_timeline_short', { n: figure })}</span>
      <div className="tl">
        <div className="axis" />
        {ticks.map((t) => <div key={t.at} className="tick" style={{ left: `${x(t.at)}%` }}><span>{t.label}</span></div>)}
        {doses.map((d, i) => (
          <div key={i}>
            <div className={`dose${unsure(d) ? ' unsure' : ''}`} style={{ left: `${x(toMs(d.date))}%` }} />
            <div className="lbl" style={{ left: `${x(toMs(d.date))}%` }}>{label(d.date)}</div>
          </div>
        ))}
        {nextDate && (
          <>
            <div className="dose next" style={{ left: `${x(toMs(nextDate))}%` }} />
            <div className="lbl" style={{ left: `${x(toMs(nextDate))}%` }}>{label(nextDate)}</div>
          </>
        )}
        <div className="today" style={{ left: `${x(toMs(TODAY))}%` }}><span>{T('today_short')}</span></div>
      </div>
      <figcaption className="figcap">{T('fig_legend')}</figcaption>
    </figure>
  )
}
