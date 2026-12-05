// The patient sheet: what the patient takes home, on paper (print / "Save as PDF")
// and as a QR per next dose. Built from the engine's answer in the browser; nothing
// is stored or sent. No patient name, birth date or booklet data; vaccines only, no brands.
import { useState } from 'react'
import type { Citation, EvaluateResponse, Text, VaccineAnswer } from '../api/contracts'
import { formatDate, hasTemplate, LANGS, t, type Lang } from '../i18n'
import { lightOf, TODAY, type Group, type Light } from '../lib/light'
import { isDated } from '../lib/plan'
import { reminderFor, reminderQrText, upcomingDate } from '../lib/reminder'
import { coadminLines, grouped, summarySentence } from '../lib/summary'
import { dueFrom, notRecommended } from '../lib/patientInfo'
import type { Session, T } from '../types'
import { PatientInfoSections } from './PatientInfo'
import { PlanTimeline } from './PlanTimeline'
import { QrCode } from './QrCode'
import { CoadminBlock } from './ResultScreens'

const DUE_NOW = new Set(['due', 'booster_due', 'catch_up'])
const ORDER: Group[] = ['today', 'later', 'doctor', 'clarify', 'nothing']

interface Props {
  lang: Lang
  res: EvaluateResponse
  session: Session
  canton: string
  branch: string
  onBack: () => void
}

/** "Title, p. 15": the answer's first citation, the one its recommendation rests on.
 *  The full list (OKP, canton, co-administration) stays on the pharmacist's result card. */
function sourceName(T: T, c: Citation): string {
  return [c.title || c.doc_id, c.page ? T('page_short', { page: c.page }) : ''].filter(Boolean).join(', ')
}

export function PatientSheet({ lang, res, session, canton, branch, onBack }: Props) {
  // The sheet's own languages, independent of the app's: the patient may read another language
  // than the pharmacist, or take it home in two. Each chosen language is one copy, on its own
  // page when printed / saved as PDF, in the order of LANGS.
  // Rehearsal shortcut, like the others in App.tsx: &sheetlangs=de,fr preselects the languages.
  const [sheetLangs, setSheetLangs] = useState<Lang[]>(() => {
    const asked = (new URLSearchParams(location.search).get('sheetlangs') ?? '').split(',')
    const valid = LANGS.filter((l) => asked.includes(l))
    return valid.length ? valid : [lang]
  })
  const T: T = (k, p) => t(lang, k, p)
  const toggle = (l: Lang) =>
    setSheetLangs((cur) => (cur.includes(l) ? (cur.length > 1 ? cur.filter((x) => x !== l) : cur) : [...cur, l]))
  const chosen = LANGS.filter((l) => sheetLangs.includes(l))

  return (
    <section className="sheet">
      <div className="sheet-controls no-print">
        <button type="button" className="link" onClick={onBack}>← {T('patient_back')}</button>
        <div className="lang" role="group" aria-label={T('sheet_language')}>
          <span className="sheet-lang-label">{T('sheet_language')}</span>
          {LANGS.map((l) => (
            <button key={l} type="button" className={sheetLangs.includes(l) ? 'active' : ''} aria-pressed={sheetLangs.includes(l)}
              onClick={() => toggle(l)}>{l.toUpperCase()}</button>
          ))}
        </div>
        <button type="button" className="primary" onClick={() => window.print()}>
          {T(chosen.length > 1 ? 'sheet_print_n' : 'sheet_print', { n: chosen.length })}
        </button>
      </div>
      {chosen.map((l) => (
        <SheetCopy key={l} lang={l} res={res} session={session} canton={canton} branch={branch} />
      ))}
    </section>
  )
}

/** One copy of the sheet, all in one language. */
function SheetCopy({ lang: sheetLang, res, session, canton, branch }: Omit<Props, 'onBack'>) {
  const T: T = (k, p) => t(sheetLang, k, p)

  const requested = new Set(session.entry.vaccines)
  const ptReason = (a: VaccineAnswer) => {
    const r = a.reasons?.[0]
    return r && hasTemplate(sheetLang, `pt_${r.template}`) ? r : null
  }
  // The vaccines the patient asked about or that are due (now or later); only those with a plain-language text.
  const items = res.answers
    .filter((a) => requested.has(a.vaccine) || DUE_NOW.has(a.status) || upcomingDate(a))
    .filter((a) => ptReason(a))
  // The same headings as the result page (lib/light.ts groupOf), in the patient's words.
  const groups = grouped(items, requested)
  const lines = coadminLines(res, groups.today)
  // A vaccine whose next date is in the timeline below gets its QR there, not twice.
  const inPlan = new Set((res.plan ?? []).filter(isDated).map((p) => p.vaccine))

  return (
    <article className="sheet-copy" lang={sheetLang}>
      <header className="sheet-head">
        <h2>{T('sheet_title')}</h2>
        <div>
          <p>{branch.trim() ? T('sheet_pharmacy', { branch: branch.trim(), canton }) : T('sheet_pharmacy_canton', { canton })}</p>
          <p>{T('sheet_date', { date: formatDate(TODAY) })}</p>
        </div>
      </header>

      {items.length === 0 && <p className="sheet-empty">{T('sheet_empty')}</p>}
      {items.length > 0 && <p className="sheet-summary">{summarySentence(T, groups, 'sheet_summary')}</p>}
      {lines.length > 0 && <CoadminBlock T={T} lines={lines} patient />}

      {ORDER.filter((g) => groups[g].length > 0).map((g) => (
        <section key={g} className="sheet-group">
          <h3 className="sheet-group-title">{T(`sheet_group_${g}`)}</h3>
          {groups[g].map((a) => <SheetItem key={a.vaccine} T={T} a={a} light={lightOf(a, requested.has(a.vaccine))} reason={ptReason(a)!} group={g} qrBelow={inPlan.has(a.vaccine)} />)}
        </section>
      ))}

      <PlanTimeline T={T} lang={sheetLang} res={res} />

      {items.length > 0 && <p className="sheet-decides">{T('sheet_decides')}</p>}
      <footer className="sheet-foot">
        <p>{T('patient_disclaimer')}</p>
        <p>{T('sheet_privacy')}</p>
      </footer>
    </article>
  )
}

/** One vaccine on the sheet: status, date, where, why, source, then protects against / what to expect / cost, QR
 *  (the QR sits in the timeline below when the vaccine's date is there). */
function SheetItem({ T, a, light, reason, group, qrBelow }: { T: T; a: VaccineAnswer; light: Light; reason: Text; group: Group; qrBelow: boolean }) {
  const next = upcomingDate(a)
  const from = dueFrom(a)
  const qr = qrBelow ? null : reminderQrText(T, a)
  const ics = qrBelow ? null : reminderFor(T, a)
  return (
    <section className="sheet-item">
      <div className="sheet-text">
        <h4>{T(`vaccine_${a.vaccine}`)}</h4>
        {/* One "when" line. "When: now" only where the heading doesn't already say it (Today, At your
            doctor's); a later dose, or the age it is recommended from, replaces "not due today". */}
        {from
          ? <p className="sheet-status"><strong>{T(from.template, from.params ?? {})}</strong></p>
          : next && a.status === 'not_due'
            ? <p className="sheet-status"><strong>{T('sheet_next_date', { date: next })}</strong></p>
            : (
              <p className="sheet-status"><strong>{T(notRecommended(a) ? 'pt_status_not_recommended' : `pt_status_${a.status}`)}</strong>
                {next
                  ? <span className="sheet-date"> · {T('sheet_next_date', { date: next })}</span>
                  : DUE_NOW.has(a.status) && group !== 'today' && group !== 'doctor' && <span className="sheet-date"> · {T('sheet_now')}</span>}
              </p>
            )}
        {light === 'red' && a.status !== 'doctor_needed' && <p>{T('pt_where_doctor')}</p>}
        <p>{T(`pt_${reason.template}`, reason.params)}</p>
        {a.citations?.[0] && <p className="sheet-source">{T('sheet_source')}: {sourceName(T, a.citations[0])}</p>}
        {/* Protects against · What to expect · Cost (the coverage note with its sources), each sourced. */}
        <PatientInfoSections T={T} answer={a} />
        {ics && <button type="button" className="no-print" onClick={ics}>{T('reminder_download')}</button>}
      </div>
      {qr && next && (
        <figure className="sheet-qr">
          <QrCode text={qr} label={T('sheet_qr_label', { date: next })} />
          <figcaption>{T('sheet_qr_caption')}</figcaption>
        </figure>
      )}
    </section>
  )
}
