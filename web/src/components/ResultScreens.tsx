// The result page (cards, referral banner, "Your answers") and the patient "Why?" screen.
import { useState } from 'react'
import { formatDate } from '../i18n'
import type { Citation, EvaluateResponse, Vaccine, VaccineAnswer } from '../api/contracts'
import { LIGHT_ORDER, lightOf, type Light } from '../lib/light'
import { reminderFor, reminderQrText } from '../lib/reminder'
import type { Session, T } from '../types'
import { QrCode } from './QrCode'
import { ResultCard, SourceList } from './ResultCard'
import AnimatedContent from './reactbits/AnimatedContent'
import CountUp from './reactbits/CountUp'

interface ResultsProps {
  T: T
  res: EvaluateResponse
  session: Session
  hasPatientText: (a: VaccineAnswer) => boolean
  onPatient: (v: Vaccine) => void
  onSheet: () => void
  onChangeAnswer: (fact: string, value: 'yes' | 'no') => void
  onChangeBooklet: (() => void) | null
  onChangeEntry: (() => void) | null
}

export function ResultsScreen({ T, res, session, hasPatientText, onPatient, onSheet, onChangeAnswer, onChangeBooklet, onChangeEntry }: ResultsProps) {
  const [open, setOpen] = useState<Set<Vaccine>>(new Set())
  const toggle = (v: Vaccine) => setOpen((s) => {
    const n = new Set(s)
    if (n.has(v)) n.delete(v)
    else n.add(v)
    return n
  })

  const requested = new Set(session.entry.vaccines)
  const rows = res.answers
    .map((a) => ({ a, light: lightOf(a, requested.has(a.vaccine)) }))
    .sort((x, y) => LIGHT_ORDER[x.light] - LIGHT_ORDER[y.light])
  const count = (l: Light) => rows.filter((r) => r.light === l).length
  // Booklet entries the pharmacist kept, per vaccine, for the dose timelines.
  const kept = session.rows.filter((r) => r.decision !== 'rejected').map((r) => ({ ...r.entry, confirmed: r.decision === 'confirmed' || Boolean(r.entry.confirmed) }))

  // A hard stop applies to the whole visit: say so once, at the top.
  const stops = new Map<string, Citation[]>()
  for (const a of res.answers) {
    for (const r of a.reasons ?? []) if (r.template.startsWith('stop_')) stops.set(r.template, a.citations ?? [])
  }

  // Which rules and which data answered (audit): page footer and every opened row.
  const versions = `${T('ui_rules_version')}: ${res.rules_version} · ${T('ui_data_version')}: ${res.data_version}`

  return (
    <section>
      <div className="results-head">
        <h2>{T('results_title')}</h2>
        <div className="results-tools">
          <span className="hint">{T('results_hint')}</span>
          <button type="button" onClick={onSheet}>{T('sheet_open')}</button>
        </div>
      </div>
      {!session.hasBooklet && <p className="hint">{T('results_no_booklet')}</p>}
      <ul className="summary-line">
        {(['green', 'amber', 'red', 'grey'] as const).map((l) => count(l) > 0 && (
          <li key={l}><span className={`dot ${l}`} aria-hidden="true" /><b><CountUp to={count(l)} duration={0.6} trigger="load" /></b>{T(`summary_${l}`)}</li>
        ))}
      </ul>
      {[...stops].map(([template, cites]) => (
        <div className="referral" key={template} role="alert">
          <strong>{T('referral_title')}</strong> – {T(template)}
          <SourceList T={T} citations={cites} />
        </div>
      ))}
      <AnimatedContent className="vtable" role="list" trigger="mount" distance={14} duration={0.45} stagger={0.04} ease="power2.out">
        <div className="vgrid vhead" aria-hidden="true">
          <span /><span>{T('col_vaccine')}</span><span>{T('col_recommendation')}</span><span>{T('col_here')}</span><span>{T('col_okp')}</span><span />
        </div>
        {rows.map(({ a, light }, i) => (
          <ResultCard key={a.vaccine} T={T} answer={a} light={light} figure={i + 1} versions={versions}
            history={kept.filter((h) => h.vaccine === a.vaccine)}
            open={open.has(a.vaccine)} onToggle={() => toggle(a.vaccine)}
            onPatient={hasPatientText(a) ? () => onPatient(a.vaccine) : null} onReminder={reminderFor(T, a)} />
        ))}
      </AnimatedContent>
      {!session.hasBooklet && session.manualEntry && session.manualSource === 'memory' && (session.manualDoses?.length ?? 0) > 0 && (
        <div className="reported">
          <strong>{T('reported_results_title')}</strong>
          <ul>{(session.manualDoses ?? []).map((d, i) => (
            <li key={i}>{T(`vaccine_${d.vaccine}`)} · {d.date ? formatDate(d.date) : T('manual_date_unknown')}</li>
          ))}</ul>
          <p className="hint">{T('reported_results_hint')}</p>
        </div>
      )}
      <AnswersPanel T={T} session={session} onChange={onChangeAnswer} onChangeBooklet={onChangeBooklet} onChangeEntry={onChangeEntry} />
      <p className="version">{versions}</p>
    </section>
  )
}

interface PanelProps {
  T: T
  session: Session
  onChange: (fact: string, value: 'yes' | 'no') => void
  onChangeBooklet: (() => void) | null
  onChangeEntry: (() => void) | null
}

/** The jury's "change one fact": one click, new answer, new timer. */
function AnswersPanel({ T, session, onChange, onChangeBooklet, onChangeEntry }: PanelProps) {
  const facts = session.facts as Record<string, string | undefined>
  if (!session.answered.length && !onChangeBooklet && !onChangeEntry) return null
  return (
    <section className="answers-panel">
      <h3>{T('answers_title')}</h3>
      {session.answered.length > 0 && <p className="hint">{T('answers_hint')}</p>}
      <ul>
        {session.answered.map((f) => (
          <li key={f}>
            <span>{T(`fact_${f}`)}</span>
            <div className="segmented" role="group">
              {(['yes', 'no'] as const).map((v) => (
                <button key={v} type="button" className={facts[f] === v ? 'active' : ''} aria-pressed={facts[f] === v}
                  onClick={() => onChange(f, v)}>{T(v)}</button>
              ))}
            </div>
          </li>
        ))}
      </ul>
      <div className="actions">
        {onChangeBooklet && <button type="button" onClick={onChangeBooklet}>{T('change_booklet')}</button>}
        {onChangeEntry && <button type="button" onClick={onChangeEntry}>{T('change_entry')}</button>}
      </div>
    </section>
  )
}

export function PatientScreen({ T, answer: a, onBack }: { T: T; answer: VaccineAnswer; onBack: () => void }) {
  const reason = a.reasons?.[0]
  const reminder = reminderFor(T, a)
  const qr = reminderQrText(T, a)
  return (
    <section className="card patient">
      <button type="button" className="link" onClick={onBack}>← {T('patient_back')}</button>
      <h2>{T('patient_title')}</h2>
      <h3>{T(`vaccine_${a.vaccine}`)}</h3>
      {reason && <p className="big">{T(`pt_${reason.template}`, reason.params)}</p>}
      <h4>{T('patient_side_effects')}</h4>
      {/* Side effects are not in the official sources we use: a pointer, no claim of our own. */}
      <p>{T('pt_side_effects_leaflet')}</p>
      {reminder && a.next_date && (
        <div className="reminder">
          <h4>{T('reminder')}</h4>
          <p>{T('ui_next_date', { date: a.next_date })}</p>
          <button type="button" onClick={reminder}>{T('reminder_download')}</button>
          {qr && <figure className="sheet-qr"><QrCode text={qr} label={T('sheet_qr_label', { date: a.next_date })} /><figcaption>{T('sheet_qr_caption')}</figcaption></figure>}
        </div>
      )}
      <p className="disclaimer">{T('patient_disclaimer')}</p>
      <details>
        <summary>{T('sources')}</summary>
        <SourceList T={T} citations={a.citations ?? []} />
      </details>
    </section>
  )
}
