// Personal data read from the booklet's first page ("Données personnelles":
// date of birth, sex). Only certain reads pre-fill the form; anything else is
// typed in by the pharmacist. Never guessed (e.g. never from the first name).
//
// PROPOSAL for the contract (WP3 + all): /read-booklet returns
// { person: BookletPerson | null, entries: HistoryEntry[] } instead of a bare list.
// client.readBooklet accepts both shapes, so nothing breaks until then.
import type { HistoryEntry } from '../api/contracts'
import type { Sex } from '../demo'
import type { EntryForm } from '../types'

export interface BookletPerson {
  birth_date: string | null // null = not found or unreadable
  sex: 'f' | 'm' | null
  confidence: number // 0..1, like HistoryEntry
  raw_text: string | null // what the reader saw
}

export interface BookletRead { person: BookletPerson | null; entries: HistoryEntry[] }

/** Same threshold as booklet entries (reader/README.md). */
export const isCertain = (p: BookletPerson | null): boolean => p !== null && p.confidence >= 0.8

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

export const validAge = (age: string): boolean => {
  const n = Number(age)
  return age !== '' && Number.isInteger(n) && n >= 0 && n <= 130
}
