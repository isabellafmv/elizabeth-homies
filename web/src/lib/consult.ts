// Patient self-scan: "should I see the pharmacist?" from the engine's answer.
// The engine decides every status and date; this file only sums them up for the
// patient, the way lib/light.ts does for the pharmacist. When in doubt it says
// "consult": a self-scan never says "no vaccination needed" on an open question.
// No runtime imports, so `npm test` can load it directly.
import type { HistoryEntry, Vaccine, VaccineAnswer } from '../api/contracts'

/** consult: please see us. depends: only if one of `openFacts` applies. none: nothing due today. */
export type Verdict = 'consult' | 'depends' | 'none'

/** Why "consult", as i18n ids (ps_why_*), in a fixed order. */
export type ConsultWhy = 'nothing_read' | 'no_age' | 'due' | 'doctor' | 'unclear'

export interface Consult {
  verdict: Verdict
  why: ConsultWhy[]
  due: Vaccine[] // due now: due, booster_due, catch_up
  doctor: Vaccine[] // doctor_needed
  openFacts: string[] // facts the engine still needs to say whether a vaccine is recommended
  upcoming: { vaccine: Vaccine; date: string }[] // next doses after today, soonest first
}

export const DUE_NOW = new Set(['due', 'booster_due', 'catch_up'])

// Facts that change whether a vaccine is recommended. Not the ones that only matter on the
// day of the injection (ill today, earlier severe reaction): those are asked at the counter.
export const RISK_FACTS = [
  'pregnant', 'immunodeficiency', 'chronic_illness', 'tbe_exposure', 'recent_injury',
  'pcv_risk_condition', 'men_risk_condition', 'rsv_high_risk', 'rsv_very_high_risk',
]

export interface ScanRow { entry: HistoryEntry; certain: boolean }

export function consultOf(answers: VaccineAnswer[], rows: ScanRow[], ageKnown: boolean, today: string): Consult {
  const due = answers.filter((a) => DUE_NOW.has(a.status)).map((a) => a.vaccine)
  const doctor = answers.filter((a) => a.status === 'doctor_needed').map((a) => a.vaccine)
  const unclear = rows.some((r) => !r.certain)
    || answers.some((a) => (a.reasons ?? []).some((r) => r.template === 'history_unclear'))
  const open = new Set(answers.filter((a) => a.status === 'info_missing').flatMap((a) => a.missing_facts ?? []))
  const openFacts = RISK_FACTS.filter((f) => open.has(f))
  const upcoming = answers
    .filter((a) => a.next_date && a.next_date > today)
    .map((a) => ({ vaccine: a.vaccine, date: a.next_date as string }))
    .sort((x, y) => x.date.localeCompare(y.date))

  const why: ConsultWhy[] = []
  if (rows.length === 0) why.push('nothing_read')
  if (!ageKnown) why.push('no_age')
  if (due.length) why.push('due')
  if (doctor.length) why.push('doctor')
  if (unclear) why.push('unclear')

  const verdict: Verdict = why.length ? 'consult' : openFacts.length ? 'depends' : 'none'
  return { verdict, why, due, doctor, openFacts, upcoming }
}

/** What the booklet says about one vaccine: doses with a date, the last one, and any unsure read. */
export function bookletSays(rows: ScanRow[], v: Vaccine): { doses: number; last: string | null; unsure: boolean } {
  const mine = rows.filter((r) => r.entry.vaccine === v)
  const dates = mine.map((r) => r.entry.date).filter((d): d is string => Boolean(d)).sort()
  return { doses: mine.length, last: dates.at(-1) ?? null, unsure: mine.some((r) => !r.certain) }
}
