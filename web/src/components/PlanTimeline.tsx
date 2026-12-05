// "Your next vaccinations": the take-home timeline (EvaluateResponse.plan, engine/plan.py).
// Full on the patient sheet (a QR per dated item, one .ics for all), compact on the
// pharmacist's result page so they can explain it. Built in the browser; nothing stored or sent.
import type { Citation, EvaluateResponse, PlanItem } from '../api/contracts'
import type { Lang } from '../i18n'
import { askDoctor, downloadAllPlan, downloadPlanItem, isDated, noteText, planQrText, whenLabel } from '../lib/plan'
import type { T } from '../types'
import { QrCode } from './QrCode'

/** "Title, p. 15": the first passage the item's date rests on. */
function sourceName(T: T, c: Citation): string {
  return [c.title || c.doc_id, c.page ? T('page_short', { page: c.page }) : ''].filter(Boolean).join(', ')
}

interface Props {
  T: T
  lang: Lang
  res: EvaluateResponse
  compact?: boolean
}

export function PlanTimeline({ T, lang, res, compact = false }: Props) {
  const plan = res.plan ?? []
  const doctor = askDoctor(res.answers)
  if (!plan.length && !doctor.length) return null
  const all = downloadAllPlan(T, plan)
  const qrs = compact ? [] : plan.filter(isDated).map((p) => ({ p, text: planQrText(T, p) })).filter((q) => q.text)

  return (
    <section className={`plan${compact ? ' plan-compact' : ''}`} aria-labelledby={compact ? 'plan-title-ph' : undefined}>
      <h3 className="plan-title" id={compact ? 'plan-title-ph' : undefined}>{T(compact ? 'plan_title_pharmacist' : 'plan_title')}</h3>
      {plan.length > 0 && (
        <ol className="plan-list">
          {plan.map((p, i) => <PlanRow key={`${p.vaccine}-${p.kind}-${p.when ?? i}`} T={T} lang={lang} p={p} compact={compact} />)}
        </ol>
      )}
      {doctor.length > 0 && <p className="plan-doctor">{T('plan_ask_doctor', { list: doctor })}</p>}
      {all && <button type="button" className="no-print plan-all" onClick={all}>{T('plan_add_all')}</button>}
      {qrs.length > 0 && (
        <div className="plan-qrs">
          <p className="plan-qr-title"><strong>{T('plan_qr_title')}</strong> · {T('plan_qr_caption')}</p>
          <div className="plan-qr-grid">
            {qrs.map(({ p, text }) => (
              <figure key={`${p.vaccine}-${p.when}`} className="plan-qr">
                <QrCode text={text!} label={T('sheet_qr_label', { date: p.when })} />
                <figcaption><strong>{T(`vaccine_${p.vaccine}`)}</strong><br />{whenLabel(T, lang, p)}</figcaption>
              </figure>
            ))}
          </div>
        </div>
      )}
      <p className="plan-footer">{T('plan_footer')}</p>
    </section>
  )
}

function PlanRow({ T, lang, p, compact }: { T: T; lang: Lang; p: PlanItem; compact: boolean }) {
  const note = noteText(T, lang, p)
  const ics = compact ? null : downloadPlanItem(T, p)
  return (
    <li className={`plan-row plan-${p.when_precision}`}>
      <span className="plan-when">{whenLabel(T, lang, p)}</span>
      <span className="plan-what">
        <strong>{T(`vaccine_${p.vaccine}`)}</strong> · {T(p.reason.template, p.reason.params)}
        {note && <> {note}</>}
        {p.citations?.[0] && <span className="plan-source"> {T('sheet_source')}: {sourceName(T, p.citations[0])}</span>}
        {ics && <button type="button" className="link no-print plan-ics" onClick={ics}>{T('reminder_download')}</button>}
      </span>
    </li>
  )
}
