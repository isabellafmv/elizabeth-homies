// Personal data read from the booklet's first page ("Données personnelles":
// date of birth, sex). Only certain reads pre-fill the form; anything else is
// typed in by the pharmacist. Never guessed (e.g. never from the first name).
// Shape: BookletPerson from POST /read-booklet (contracts/models.py, generated types).
import type { BookletPerson } from '../api/contracts'
import type { Sex } from '../demo'
import { MIN_READ_CONFIDENCE } from './constants'
import type { EntryForm } from '../types'

/** Same rule as booklet entries (engine/facts.py usable): confident enough and no reader flag. */
export const isCertain = (p: BookletPerson | null): boolean =>
  p !== null && (p.confidence ?? 0) >= MIN_READ_CONFIDENCE && (p.flags?.length ?? 0) === 0

/** Age in whole years on `today` (both ISO dates). */
export function ageAt(birth: string, today: string): number {
  const [by, bm, bd] = birth.split('-').map(Number)
  const [ty, tm, td] = today.split('-').map(Number)
  return ty - by - (tm < bm || (tm === bm && td < bd) ? 1 : 0)
}

/** Fill only empty fields, and only from a certain read. What the pharmacist typed wins. */
export function fillFromPerson(entry: EntryForm, p: BookletPerson | null, today: string): EntryForm {
  if (p === null || !isCertain(p)) return entry
  return {
    ...entry,
    age: entry.age === '' && p.birth_date ? String(ageAt(p.birth_date, today)) : entry.age,
    sex: entry.sex === 'x' && p.sex ? (p.sex as Sex) : entry.sex,
    error: false,
  }
}

/** The booklet's birth date, if it was read with certainty and agrees with the age in the form. */
export function birthDateFor(entry: EntryForm, p: BookletPerson | null, today: string): string | null {
  if (!isCertain(p) || !p?.birth_date) return null
  return entry.age !== '' && Number(entry.age) === ageAt(p.birth_date, today) ? p.birth_date : null
}

export const validAge = (age: string): boolean => {
  const n = Number(age)
  return age !== '' && Number.isInteger(n) && n >= 0 && n <= 130
}
