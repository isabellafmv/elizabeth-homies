import type { HistoryEntry, PatientFacts, Vaccine } from './api/contracts'
import type { DemoId, Sex } from './demo'
import type { BookletPerson } from './api/contracts'

export type Screen = 'setup' | 'start' | 'entry' | 'booklet' | 'questions' | 'results' | 'patient' | 'sheet'
  // patient self-scan (components/PatientScan.tsx)
  | 'p_welcome' | 'p_camera' | 'p_reading' | 'p_age' | 'p_result' | 'p_failed'

/** Render a template in the current language. */
export type T = (template: string, params?: Record<string, unknown>) => string

export type Decision = 'certain' | 'pending' | 'confirmed' | 'rejected'
/** original: the reader's values, kept when the pharmacist edits the row (undo restores them). */
export interface BookletRow { entry: HistoryEntry; decision: Decision; original?: HistoryEntry }

export interface EntryForm { age: string; sex: Sex; vaccines: Vaccine[]; error: boolean }

/** Everything about the current patient. Lives in React state only; "clear session" drops it. */
export interface Session {
  demo: DemoId | null
  manual: boolean
  entry: EntryForm
  facts: Omit<PatientFacts, 'age' | 'birth_date' | 'sex' | 'history'> // yes/no answers, incl. has_record
  answered: string[] // facts answered on the question screen, in order (for "Your answers")
  rows: BookletRow[]
  person: BookletPerson | null // personal data read from the booklet, if any
  hasBooklet: boolean
  detailsDone: boolean // the details step (age, sex, booklet check) was confirmed once
  bookletChecked: boolean // ... after the booklet was read (it may be confirmed while still reading)
  timerStart: number | null
  timerStop: number | null
  patient: Vaccine | null
  autoNo: boolean // rehearsal shortcut (?skip=1): answer every question "no"
  autoSheet: boolean // rehearsal shortcut (?sheet=1): open the patient sheet once the result is there
}

export const HARD_STOPS = ['pregnant', 'immunodeficiency', 'has_record', 'previous_severe_reaction', 'acute_illness_today']

export const freshSession = (): Session => ({
  demo: null,
  manual: false,
  entry: { age: '', sex: 'x', vaccines: [], error: false },
  facts: {},
  answered: [],
  rows: [],
  person: null,
  hasBooklet: false,
  detailsDone: false,
  bookletChecked: false,
  timerStart: null,
  timerStop: null,
  patient: null,
  autoNo: false,
  autoSheet: false,
})
