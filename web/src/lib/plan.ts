// The patient's timeline (EvaluateResponse.plan, engine/plan.py): when each item is, in words,
// and its calendar entry. The engine decides every date; this file only formats them.
// Nothing is stored or sent: calendar text goes into a downloaded file or a QR.
import type { PlanItem, VaccineAnswer } from '../api/contracts'
import type { Lang } from '../i18n'
import type { T } from '../types'
import { ALARM_SAME_DAY, buildIcsCalendar, buildQrIcs, downloadIcs, type IcsEvent } from './ics.ts'
import { TODAY } from './light.ts'

const LOCALE: Record<Lang, string> = { de: 'de-CH', fr: 'fr-CH', en: 'en-GB', it: 'it-CH' }

/** "2027-10-15" -> "15. Oktober 2027" / "15 octobre 2027" / "15 October 2027" / "15 ottobre 2027". */
export function longDate(lang: Lang, iso: string, withYear = true): string {
  const opts: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'long', timeZone: 'UTC', ...(withYear ? { year: 'numeric' } : {}) }
  return new Intl.DateTimeFormat(LOCALE[lang], opts).format(new Date(`${iso}T00:00:00Z`))
}

/** "10-15" (month-day from a rule file) -> "15. Oktober". */
export function monthDay(lang: Lang, md: string): string {
  return longDate(lang, `2000-${md}`, false)
}

/** When, in words: "Now", "15.12.2026", "from 02.08.2034", "15 October – 31 December 2027", "from age 65". */
export function whenLabel(T: T, lang: Lang, p: PlanItem): string {
  switch (p.when_precision) {
    case 'now': return T('plan_when_now')
    case 'date': return T('plan_when_from', { date: p.when })
    case 'from_date': return T('plan_when_from', { date: p.when })
    case 'from_age': return T('plan_when_from_age', { age: p.reason.params?.age })
    case 'season':
      return p.window_end
        ? T('plan_when_season', { start: longDate(lang, p.when!, p.when!.slice(0, 4) !== p.window_end.slice(0, 4)), end: longDate(lang, p.window_end) })
        : T('plan_when_season_open', { start: longDate(lang, p.when!) })
  }
}

/** The item's note (RSV: best time in the year) with its month-days in words. */
export function noteText(T: T, lang: Lang, p: PlanItem): string | null {
  if (!p.note) return null
  const params = { ...p.note.params }
  for (const k of ['start', 'end']) if (typeof params[k] === 'string') params[k] = monthDay(lang, params[k] as string)
  return T(p.note.template, params)
}

/** Items with a calendar date: not "now" (that is today's visit) and not "from age N" (no date known). */
export function isDated(p: PlanItem): boolean {
  return Boolean(p.when) && p.when_precision !== 'now' && p.when_precision !== 'from_age' && p.when! > TODAY
}

const UID_CODE: Record<PlanItem['vaccine'], string> = {
  influenza: 'flu', covid19: 'cov', tbe: 'tbe', herpes_zoster: 'hz', dtp: 'dtp', pneumococcal: 'pnc', meningococcal: 'men', rsv: 'rsv',
}

/** Calendar entry for one dated item. Same uid as the old per-dose reminder (lib/reminder.ts), so
 *  scanning both updates one event. A season is a reminder on its first day; a date the day before. */
export function planEvent(T: T, p: PlanItem): IcsEvent | null {
  if (!isDated(p)) return null
  const name = T(`event_${p.vaccine}`)
  const dose = p.reason.params?.dose
  const title =
    p.when_precision === 'season' ? T('plan_event_season', { vaccine: name })
    : p.kind === 'seasonal' ? T('plan_event_from', { vaccine: name })
    : typeof dose === 'number' ? T('event_title_dose', { vaccine: name, dose })
    : name
  return {
    date: p.when!,
    title,
    description: T('event_description'),
    alarmText: T('event_alarm'),
    alarmTrigger: p.when_precision === 'season' ? ALARM_SAME_DAY : undefined,
    uid: `${p.when!.replaceAll('-', '')}-${UID_CODE[p.vaccine]}`,
    stamp: new Date(`${TODAY}T00:00:00Z`),
  }
}

export function planQrText(T: T, p: PlanItem): string | null {
  const e = planEvent(T, p)
  return e ? buildQrIcs(e) : null
}

export function downloadPlanItem(T: T, p: PlanItem): (() => void) | null {
  const e = planEvent(T, p)
  return e ? () => downloadIcs(`${p.vaccine}-${e.date}.ics`, buildIcsCalendar([e])) : null
}

/** One .ics with every dated item ("Add all to calendar"); null if there is none. */
export function downloadAllPlan(T: T, plan: PlanItem[]): (() => void) | null {
  const events = plan.map((p) => planEvent(T, p)).filter((e): e is IcsEvent => e !== null)
  return events.length ? () => downloadIcs(`vaccinations-${TODAY}.ics`, buildIcsCalendar(events)) : null
}

/** Vaccines that need a doctor: the timeline says "ask your doctor" instead of a date. */
export function askDoctor(answers: VaccineAnswer[]): VaccineAnswer['vaccine'][] {
  return answers.filter((a) => a.status === 'doctor_needed').map((a) => a.vaccine)
}
