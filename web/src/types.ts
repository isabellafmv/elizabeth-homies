import type { HistoryEntry, PatientFacts, Vaccine } from './api/contracts'
import type { DemoId, Sex } from './demo'
import type { BookletPerson } from './api/contracts'

export type Screen = 'setup' | 'start' | 'entry' | 'booklet' | 'questions' | 'results' | 'patient' | 'sheet'

/** Render a template in the current language. */
export type T = (template: string, params?: Record<string, unknown>) => string

export type Decision = 'certain' | 'pending' | 'confirmed' | 'rejected'
export interface BookletRow { entry: HistoryEntry; decision: Decision }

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
  timerStart: number | null
  timerStop: number | null
  patient: Vaccine | null
  autoNo: boolean // rehearsal shortcut (?skip=1): answer every question "no"
  autoSheet: boolean // rehearsal shortcut (?sheet=1): open the patient sheet once the result is there
}

// Asked for every answer (ask: always in engine/rules/_hard_stops.yaml), so the booklet
// cannot make them unnecessary: they may be answered while the booklet is being read.
// The engine still decides whether each is asked (next_questions).
export const EARLY_QUESTIONS = ['pregnant', 'immunodeficiency']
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
  timerStart: null,
  timerStop: null,
  patient: null,
  autoNo: false,
  autoSheet: false,
})
