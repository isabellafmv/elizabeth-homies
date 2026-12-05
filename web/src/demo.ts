// The demo cases from stella/DEMO_SCRIPT.md (fictional data from the GSK pack), plus the GSK
// example at 65 (flu + shingles both due: shows the co-administration line).
// They are ordinary requests: with the real API they go to /evaluate like any
// typed-in case; in mock mode (npm run dev:mock) api/mock.ts answers them from
// fixtures recorded from the real engine.
import type { HistoryEntry, Vaccine, YesNoUnknown } from './api/contracts'
import type { Lang } from './i18n'
import demoCases from './demo_cases.json'
import { MIN_READ_CONFIDENCE } from './lib/constants'
import type { BookletPerson } from './api/contracts'

export type DemoId = 'gsk' | 'gsk65' | 'rochat' | 'morand'
export type Sex = 'f' | 'm' | 'x'

export interface DemoCase {
  id: DemoId
  titleKey: string
  canton: string // the pharmacy's canton the demo was prepared for
  lang: Lang
  age: number
  sex: Sex
  vaccines: Vaccine[] // requested; empty = all eight
  hasRecord: YesNoUnknown
  booklet: HistoryEntry[] // as the booklet reader would return it
  person: BookletPerson | null // "Données personnelles" as read from page 1; pre-fills age and sex
}

// The data lives in demo_cases.json, so scripts/dump_demo_fixtures.py replays exactly
// these cases through the real engine for mock mode (api/fixtures/*.json).
// Low-confidence entries (< MIN_READ_CONFIDENCE) must be confirmed by the pharmacist (reader/README.md).
export const DEMO_CASES = demoCases as DemoCase[]

/** Booklet entries the pharmacist has to confirm or reject (same rule as engine/facts.py usable()). */
export const needsConfirmation = (e: HistoryEntry): boolean =>
  e.vaccine == null || e.date == null || (e.confidence ?? 1) < MIN_READ_CONFIDENCE || (e.flags?.length ?? 0) > 0
