import { useState, type ReactNode } from 'react'
import type { Citation, HistoryEntry, VaccineAnswer } from '../api/contracts'
import { formatDate } from '../i18n'
import { MIN_READ_CONFIDENCE } from '../lib/constants'
import { TODAY, type Light } from '../lib/light'
import { mergeReasons } from '../lib/reasons'
import { YES_NO_FACTS, type T } from '../types'
import { YesNoQuestion } from './FlowScreens'
import { hasPatientInfo } from '../lib/patientInfo'
import { PatientInfoSections } from './PatientInfo'

interface Props {
  T: T
  answer: VaccineAnswer
  light: Light
  history?: HistoryEntry[] // this vaccine's booklet entries the pharmacist kept
  figure?: number // figure number for the dose timeline; none (assistant chat) → no timeline
  versions: string // rules and data version, for the audit
  open: boolean
  onToggle: () => void
  onPatient: (() => void) | null
  onReminder: (() => void) | null
  // An open fact of this answer, asked right in the card (result page). None → only listed.
  onAnswer?: ((fact: string, value: 'yes' | 'no') => void) | null
  onEnterFact?: (() => void) | null // facts typed in on the details step (birth date)
}

const NEEDED = new Set(['due', 'booster_due', 'catch_up'])

type Tone = 'ok' | 'warn' | 'no' | 'later' | 'muted'
// Icon AND text on every chip, never colour alone. The icon is decoration (aria-hidden).
const ICON: Record<Tone, string> = { ok: '✓', warn: '!', no: '✕', later: '→', muted: '–' }

function Chip({ label, tone, icon, children }: { label: string; tone: Tone; icon?: string; children: ReactNode }) {
  return (
    <span className={`chip ${tone}`}>
      <span className="chip-label">{label}</span>
      <span className="chip-value"><span className="chip-icon" aria-hidden="true">{icon ?? ICON[tone]}</span>{children}</span>
    </span>
  )
}

/** Due? — the status in words and the next date. */
function dueChip(T: T, a: VaccineAnswer) {
  const upcoming = a.next_date && a.next_date > TODAY ? a.next_date : null
  const tone: Tone = a.status === 'doctor_needed' ? 'no'
    : a.status === 'info_missing' ? 'warn'
      : NEEDED.has(a.status) ? 'ok'
        : upcoming ? 'later' : 'muted'
  return (
    <Chip label={T('chip_due')} tone={tone} icon={tone === 'warn' ? '?' : undefined}>
      {T(`status_${a.status}`)}{upcoming && <span className="date"> {T('chip_from', { date: upcoming })}</span>}
    </Chip>
  )
}

/** Allowed here? — the pharmacy canton's permission, with the low-confidence hint. */
function hereChip(T: T, a: VaccineAnswer) {
  const c = a.canton
  if (!c) return <Chip label={T('chip_here')} tone="muted">{T('chip_no_canton')}</Chip>
  const tone: Tone = c.permission === 'allowed' ? (c.low_confidence ? 'warn' : 'ok') : c.permission === 'uncertain' ? 'warn' : 'no'
  return (
    <Chip label={T('chip_here')} tone={tone} icon={c.permission === 'uncertain' ? '?' : undefined}>
      {T(`canton_${c.permission}`, { canton: c.canton })}
      {c.low_confidence && <span className="chip-hint">{T('ui_low_confidence')}</span>}
    </Chip>
  )
}

/** Covered? — the engine's coverage note (template), never a guess. */
function coveredChip(T: T, a: VaccineAnswer) {
  const tone: Tone = a.coverage === 'covered' ? 'ok' : a.coverage === 'unknown' ? 'muted' : 'warn'
  const text = a.coverage_note ? T(a.coverage_note.reason.template, a.coverage_note.reason.params) : T(`coverage_${a.coverage ?? 'unknown'}`)
  return (
    <Chip label={T('chip_covered')} tone={tone} icon={a.coverage === 'unknown' ? '?' : a.coverage === 'not_covered' ? '✕' : undefined}>
      {text}
    </Chip>
  )
}

// One card per vaccine: name, then three chips (Due? · Allowed here? · Covered?). An open fact is
// asked right in the card. The reasons, dose timeline, calculation and sources are one click away.
export function ResultCard({ T, answer: a, light, history, figure, versions, open, onToggle, onPatient, onReminder, onAnswer, onEnterFact }: Props) {
  const reasons = mergeReasons(a.reasons ?? [])
  const id = `detail-${a.vaccine}`
  const missing = a.missing_facts ?? []
  // "Patient info": the same sections as the patient sheet, opened in the card.
  const [info, setInfo] = useState(false)
  const withInfo = hasPatientInfo(a)
  const coverageCites = a.coverage_note?.citations ?? []
  const shown = new Set((a.citations ?? []).map((c) => `${c.doc_id}|${c.page}|${c.quote}`))
  const extraCoverage = coverageCites.filter((c) => !shown.has(`${c.doc_id}|${c.page}|${c.quote}`))
  return (
    <article className={`result ${light}${open ? ' open' : ''}`}>
      <button type="button" className="result-head" onClick={onToggle} aria-expanded={open} aria-controls={id}>
        <span className={`dot ${light}`} aria-hidden="true" />
        <span className="name">{T(`vaccine_${a.vaccine}`)}<small>{T(`light_${light}`)}</small></span>
        <span className="chips">{dueChip(T, a)}{hereChip(T, a)}{coveredChip(T, a)}</span>
        <span className="more"><span className="chev" aria-hidden="true">▶</span>{T('card_details')}</span>
      </button>
      {missing.length > 0 && (
        <div className="open-fact">
          <p className="tag warn">{T('card_open_question')}</p>
          {(() => {
            const ask = onAnswer ? missing.find((f) => YES_NO_FACTS.has(f)) : undefined
            const rest = missing.filter((f) => f !== ask)
            return (
              <>
                {ask && onAnswer && <YesNoQuestion T={T} fact={ask} onAnswer={onAnswer} compact />}
                {rest.length > 0 && (
                  <p className="q">{rest.map((f) => T(`fact_${f}`)).join(' · ')}
                    {onEnterFact && <> <button type="button" className="link" onClick={onEnterFact}>{T('change_entry')}</button></>}
                    {!onEnterFact && <span className="hint"> {T('card_fact_entry_hint')}</span>}
                  </p>
                )}
              </>
            )
          })()}
        </div>
      )}
      {open && (
        <div className="detail" id={id}>
          <div>
            <h4>{T('why_title')}</h4>
            {reasons.map((r, i) => <p key={i} className="why">{T(r.template, r.params)}</p>)}
            {figure !== undefined && <DoseTimeline T={T} history={history ?? []} next={a.next_date ?? null} figure={figure} vaccine={a.vaccine} />}
            {a.calculation && a.calculation.length > 0 && (
              <div className="calc">
                <h4>{T('calc_title')}</h4>
                <ol>{a.calculation.map((c, i) => <li key={i}>{T(c.template, c.params)}</li>)}</ol>
              </div>
            )}
            {a.canton?.conflict_note && <p className="notice">{a.canton.conflict_note}</p>}
            {(onPatient || onReminder || withInfo) && (
              <div className="actions">
                {onPatient && <button type="button" onClick={onPatient}>{T('patient_why')}</button>}
                {onReminder && <button type="button" onClick={onReminder}>{T('reminder_download')}</button>}
                {withInfo && (
                  <button type="button" className="link pt-info-link" aria-expanded={info} aria-controls={`${id}-pt`}
                    onClick={() => setInfo((x) => !x)}>{T('pt_info_link')}</button>
                )}
              </div>
            )}
            {withInfo && info && (
              <div className="pt-inline" id={`${id}-pt`}>
                <h4>{T('pt_info_title')}</h4>
                <PatientInfoSections T={T} answer={a} />
              </div>
            )}
          </div>
          <div>
            <h4>{T('sources')}</h4>
            <SourceList T={T} citations={[...(a.citations ?? []), ...extraCoverage, ...(a.canton ? [a.canton.citation] : [])]} />
            <p className="version">{versions}</p>
          </div>
        </div>
      )}
    </article>
  )
}

/** Verbatim passage, then document, page, title and version. MOCK placeholders are shown as such. */
/** `idPrefix` numbers the passages [P1]..[Pn] and gives each an id (`${idPrefix}${n}`),
 * so an assistant summary can link to them. */
export function SourceList({ T, citations, idPrefix }: { T: T; citations: Citation[]; idPrefix?: string }) {
  return (
    <ul className="sources">
      {citations.map((c, i) => {
        const mock = c.quote.startsWith('MOCK')
        return (
          <li key={i} className={mock ? 'mock-quote' : ''} id={idPrefix ? `${idPrefix}${i + 1}` : undefined}
            tabIndex={idPrefix ? -1 : undefined}>
            {idPrefix && <span className="pnum">[P{i + 1}] </span>}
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
