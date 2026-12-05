// Calendar reminder for the next dose (only when it lies after today): the same
// event as a downloaded .ics file and as the text inside the QR code.
import type { VaccineAnswer } from '../api/contracts'
import type { T } from '../types'
import { buildIcs, buildQrIcs, downloadIcs, type IcsEvent } from './ics'
import { TODAY } from './light'

/** The next dose's date, if it lies after today. */
export function upcomingDate(a: VaccineAnswer): string | null {
  return a.next_date && a.next_date > TODAY ? a.next_date : null
}

/** Dose number of the next dose, read from the engine's calculation ("last dose: dose 1" -> 2). Null if the engine didn't say. */
export function nextDoseNumber(a: VaccineAnswer): number | null {
  const last = a.calculation?.find((c) => c.template === 'calc_last_dose')?.params?.dose
  return typeof last === 'number' ? last + 1 : null
}

// Short, stable event id per vaccine and date: scanning twice updates the event instead of adding a second one.
const UID_CODE: Record<VaccineAnswer['vaccine'], string> = {
  influenza: 'flu', covid19: 'cov', tbe: 'tbe', herpes_zoster: 'hz', dtp: 'dtp', pneumococcal: 'pnc', meningococcal: 'men', rsv: 'rsv',
}

/** Short title and description in the given language; no patient data, no brand.
 *  Fixed id and stamp (the consultation date), so the QR doesn't change between renders. */
export function reminderEvent(T: T, a: VaccineAnswer): IcsEvent | null {
  const date = upcomingDate(a)
  if (!date) return null
  const dose = nextDoseNumber(a)
  const name = T(`event_${a.vaccine}`)
  return {
    date,
    title: dose ? T('event_title_dose', { vaccine: name, dose }) : name,
    description: T('event_description'),
    alarmText: T('event_alarm'),
    uid: `${date.replaceAll('-', '')}-${UID_CODE[a.vaccine]}`,
    stamp: new Date(`${TODAY}T00:00:00Z`),
  }
}

export function reminderFor(T: T, a: VaccineAnswer): (() => void) | null {
  const event = reminderEvent(T, a)
  if (!event) return null
  return () => downloadIcs(`${a.vaccine}-${event.date}.ics`, buildIcs(event))
}

/** The calendar text for the QR, or null if there is no next dose (or it can't fit). */
export function reminderQrText(T: T, a: VaccineAnswer): string | null {
  const event = reminderEvent(T, a)
  return event ? buildQrIcs(event) : null
}
