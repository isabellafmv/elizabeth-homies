// The result page (summary sentence, co-administration line, cards grouped by what happens next,
// referral banner, "Your answers") and the patient "Why?" screen.
import { useState } from 'react'
import type { Citation, EvaluateResponse, Vaccine, VaccineAnswer } from '../api/contracts'
import type { Lang } from '../i18n'
import { lightOf, type Group } from '../lib/light'
import { reminderFor, reminderQrText } from '../lib/reminder'
import { coadminLines, grouped, summarySentence, type CoadminLine } from '../lib/summary'
import type { Session, T } from '../types'
import { PlanTimeline } from './PlanTimeline'
import { PatientInfoSections } from './PatientInfo'
import { QrCode } from './QrCode'
import { ResultCard, SourceList } from './ResultCard'
import AnimatedContent from './reactbits/AnimatedContent'

interface ResultsProps {
  T: T
  lang: Lang
  res: EvaluateResponse
  session: Session
  hasPatientText: (a: VaccineAnswer) => boolean
  onPatient: (v: Vaccine) => void
  onSheet: () => void
  onChangeAnswer: (fact: string, value: 'yes' | 'no') => void
  onAnswerFact: (fact: string, value: 'yes' | 'no') => void
  onChangeBooklet: (() => void) | null
  onChangeEntry: (() => void) | null
}

// The order of the headings on the page. Each shows only when it has a card.
const ORDER: Group[] = ['today', 'later', 'doctor', 'clarify', 'nothing']

export function ResultsScreen({ T, lang, res, session, hasPatientText, onPatient, onSheet, onChangeAnswer, onAnswerFact, onChangeBooklet, onChangeEntry }: ResultsProps) {
  const [open, setOpen] = useState<Set<Vaccine>>(new Set())
  const [showAll, setShowAll] = useState(false)
  const toggle = (v: Vaccine) => setOpen((s) => {
    const n = new Set(s)
    if (n.has(v)) n.delete(v)
    else n.add(v)
    return n
  })

  const requested = new Set(session.entry.vaccines)
  const groups = grouped(res.answers, requested)
  const lines = coadminLines(res, groups.today)
  // "Nothing to do": the ones the patient asked about stay visible, the rest are folded.
  const nothingShown = groups.nothing.filter((a) => requested.has(a.vaccine))
  const nothingFolded = groups.nothing.filter((a) => !requested.has(a.vaccine))
  // Booklet entries the pharmacist kept, per vaccine, for the dose timelines.
  const kept = session.rows.filter((r) => r.decision !== 'rejected').map((r) => ({ ...r.entry, confirmed: r.decision === 'confirmed' || Boolean(r.entry.confirmed) }))

  // A hard stop applies to the whole visit: say so once, at the top.
  const stops = new Map<string, Citation[]>()
  for (const a of res.answers) {
    for (const r of a.reasons ?? []) if (r.template.startsWith('stop_')) stops.set(r.template, a.citations ?? [])
  }

  // Which rules and which data answered (audit): page footer and every opened row.
  const versions = `${T('ui_rules_version')}: ${res.rules_version} · ${T('ui_data_version')}: ${res.data_version}`

  const shownIn = (g: Group) => (g === 'nothing' ? [...nothingShown, ...(showAll ? nothingFolded : [])] : groups[g])
  const onPage = ORDER.flatMap(shownIn) // figure numbers follow the page order
  const card = (a: VaccineAnswer) => (
    <ResultCard key={a.vaccine} T={T} answer={a} light={lightOf(a, requested.has(a.vaccine))} figure={onPage.indexOf(a) + 1} versions={versions}
      history={kept.filter((h) => h.vaccine === a.vaccine)}
      open={open.has(a.vaccine)} onToggle={() => toggle(a.vaccine)}
      onPatient={hasPatientText(a) ? () => onPatient(a.vaccine) : null} onReminder={reminderFor(T, a)}
      onAnswer={onAnswerFact} onEnterFact={onChangeBooklet ?? onChangeEntry} />
  )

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
      <p className="summary-sentence" role="status">{summarySentence(T, groups, 'summary')}</p>
      {lines.length > 0 && <CoadminBlock T={T} lines={lines} />}
      {[...stops].map(([template, cites]) => (
        <div className="referral" key={template} role="alert">
          <strong>{T('referral_title')}</strong> – {T(template)}
          <SourceList T={T} citations={cites} />
        </div>
      ))}
      <AnimatedContent className="vtable" trigger="mount" distance={14} duration={0.45} stagger={0.04} ease="power2.out">
        {ORDER.map((g) => {
          const shown = shownIn(g)
          const folded = g === 'nothing' ? nothingFolded.length : 0
          if (!shown.length && !folded) return null
          return (
            <section key={g} className={`group group-${g}`} aria-labelledby={`group-${g}`}>
              <h3 id={`group-${g}`}>{T(`group_${g}`)} <span className="count">{groups[g].length}</span></h3>
              {shown.map(card)}
              {folded > 0 && (
                <button type="button" className="link fold" aria-expanded={showAll} onClick={() => setShowAll((x) => !x)}>
                  {showAll ? T('group_nothing_less') : T('group_nothing_more', { n: folded })}
                </button>
              )}
            </section>
          )
        })}
      </AnimatedContent>
      <PlanTimeline T={T} lang={lang} res={res} compact />
      <AnswersPanel T={T} session={session} onChange={onChangeAnswer} onChangeBooklet={onChangeBooklet} onChangeEntry={onChangeEntry} />
      <p className="version">{versions}</p>
    </section>
  )
}

/** Co-administration for the vaccines given today: one line (or one per pair), the source behind a tap. */
export function CoadminBlock({ T, lines, patient = false }: { T: T; lines: CoadminLine[]; patient?: boolean }) {
  return (
    <div className={`coadmin-line${patient ? ' sheet-coadmin' : ''}`}>
      {lines.map((l) => (
        <div key={l.vaccines.join('+')} className={`coadmin ${l.outcome}`}>
          <p>
            <span className="chip-icon" aria-hidden="true">{l.outcome === 'same_visit_ok' ? '✓' : l.outcome === 'unknown' ? '?' : '!'}</span>
            {!patient && <><strong>{T('coadmin_title')}</strong> · </>}
            {T(`${patient ? 'pt_' : ''}coadmin_line_${l.outcome}`, { list: l.vaccines })}
          </p>
          {!patient && l.citations.length > 0 && (
            <details>
              <summary>{T('coadmin_source')}</summary>
              <SourceList T={T} citations={l.citations} />
            </details>
          )}
        </div>
      ))}
    </div>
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
      {/* Protects against · What to expect · Cost, each with its official source; none without one. */}
      <PatientInfoSections T={T} answer={a} />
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
