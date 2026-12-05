// The three demo cases from stella/DEMO_SCRIPT.md (fictional data from the GSK pack).
// They are ordinary requests: with the real API they go to /evaluate like any
// typed-in case; in mock mode (npm run dev:mock) api/mock.ts answers them.
import type { HistoryEntry, Vaccine, YesNoUnknown } from './api/contracts'
import type { Lang } from './i18n'
import { MIN_READ_CONFIDENCE } from './lib/constants'
import type { BookletPerson } from './lib/person'

export type DemoId = 'gsk' | 'rochat' | 'morand'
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

// Low-confidence entries (< MIN_READ_CONFIDENCE) must be confirmed by the pharmacist (reader/README.md).
const B2_ROCHAT: HistoryEntry[] = [
  { vaccine: 'dtp', product: 'rappel Tétanos', date: '1977-01-01', confidence: 0.5, raw_text: '1977 rappel Tétanos (recopié, sans timbre)' },
  { vaccine: 'dtp', product: 'Td', date: '1984-05-14', confidence: 0.95, raw_text: 'Td 14.05.1984' },
  { vaccine: 'dtp', product: 'Td-pur', date: '2004-09-07', confidence: 0.95, raw_text: 'Td-pur 07.09.2004' },
  { vaccine: 'influenza', product: 'Vaxigrip Tetra 2024/25', date: '2024-10-21', confidence: 0.95, raw_text: 'Vaxigrip Tetra 21.10.2024' },
  { vaccine: 'influenza', product: 'Vaxigrip 2025/26', date: '2025-11-03', confidence: 0.95, raw_text: 'Vaxigrip 03.11.2025' },
  { vaccine: 'covid19', product: 'Spikevax LP.8.1', date: '2025-11-03', confidence: 0.6, raw_text: 'Spikevax LP.8.1 03.11.2025 (page « Grippe »)' },
  { vaccine: 'herpes_zoster', product: 'Shingrix', date: '2026-10-15', dose_no: 1, confidence: 0.98, raw_text: 'Shingrix (1re dose) 15.10.2026' },
]

const B5_MORAND: HistoryEntry[] = [
  { vaccine: 'dtp', product: 'Boostrix dTpa', date: '2019-06-04', confidence: 0.95, raw_text: 'Boostrix dTpa 04.06.2019' },
  { vaccine: 'meningococcal', product: 'Menveo ACWY', date: '2019-06-04', confidence: 0.95, raw_text: 'Menveo ACWY 04.06.2019' },
  { vaccine: 'meningococcal', product: 'Bexsero', date: '2026-09-12', dose_no: 1, confidence: 0.95, raw_text: 'Bexsero (1/2) 12.09.2026' },
]

export const DEMO_CASES: DemoCase[] = [
  { id: 'gsk', titleKey: 'case_gsk', canton: 'ZH', lang: 'de', age: 55, sex: 'x',
    vaccines: ['influenza', 'herpes_zoster'], hasRecord: 'yes', booklet: [], person: null },
  { id: 'rochat', titleKey: 'case_rochat', canton: 'NE', lang: 'fr', age: 67, sex: 'm',
    vaccines: [], hasRecord: 'yes', booklet: B2_ROCHAT,
    person: { birth_date: '1959-08-02', sex: 'm', confidence: 0.95, raw_text: 'Date de naissance 02.08.1959 · Sexe m' } },
  { id: 'morand', titleKey: 'case_morand', canton: 'VD', lang: 'fr', age: 19, sex: 'f',
    vaccines: ['meningococcal'], hasRecord: 'yes', booklet: B5_MORAND,
    person: { birth_date: '2007-09-30', sex: 'f', confidence: 0.95, raw_text: 'Date de naissance 30.09.2007 · Sexe F' } },
]

/** Booklet entries the pharmacist has to confirm or reject (same rule as engine/facts.py usable()). */
export const needsConfirmation = (e: HistoryEntry): boolean =>
  e.vaccine == null || e.date == null || (e.confidence ?? 1) < MIN_READ_CONFIDENCE || (e.flags?.length ?? 0) > 0
