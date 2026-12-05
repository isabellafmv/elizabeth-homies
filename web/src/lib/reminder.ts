// Calendar reminder for the next dose (only when it lies after today).
import type { VaccineAnswer } from '../api/contracts'
import type { T } from '../types'
import { buildIcs, downloadIcs } from './ics'
import { TODAY } from './light'

export function reminderFor(T: T, a: VaccineAnswer): (() => void) | null {
  if (!a.next_date || a.next_date <= TODAY) return null
  const date = a.next_date
  return () => downloadIcs(`${a.vaccine}-${date}.ics`, buildIcs({
    date,
    title: T('reminder_event', { vaccine: T(`vaccine_${a.vaccine}`) }),
    description: (a.reasons ?? []).map((r) => T(r.template, r.params)).join(' '),
  }))
}
