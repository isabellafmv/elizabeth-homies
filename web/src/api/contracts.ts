// Hand-written mirror of contracts/models.py so WP4 can start at H0.
// Once the API runs, `npm run gen:types` writes src/api/openapi.ts from the real
// schema; then replace these with re-exports from it (components['schemas'][...]).
export type YesNoUnknown = 'yes' | 'no' | 'unknown'
export type Vaccine =
  | 'influenza' | 'covid19' | 'tbe' | 'herpes_zoster'
  | 'dtp' | 'pneumococcal' | 'meningococcal' | 'rsv'
export type Lang = 'de' | 'fr' | 'it' | 'en'

export interface PharmacyProfile { canton: string; branch_name?: string; language?: Lang }

export interface HistoryEntry {
  vaccine: Vaccine | null
  product?: string | null
  date?: string | null
  dose_no?: number | null
  origin?: 'booklet' | 'stated'
  confidence?: number
  confirmed?: boolean
  raw_text?: string | null
  vaccine_code?: string | null
  flags?: string[]
}

export interface PatientFacts {
  age?: number | null
  birth_date?: string | null
  sex?: 'f' | 'm' | 'unknown'
  has_record?: YesNoUnknown
  pregnant?: YesNoUnknown
  immunodeficiency?: YesNoUnknown
  chronic_illness?: YesNoUnknown
  acute_illness_today?: YesNoUnknown
  previous_severe_reaction?: YesNoUnknown
  recent_injury?: YesNoUnknown
  history?: HistoryEntry[]
}

export interface Citation {
  doc_id: string; page?: number | null; quote: string
  version?: string | null; url?: string | null; title?: string | null
}
export interface Text { template: string; params?: Record<string, string | number | null> }

export type Status = 'due' | 'not_due' | 'booster_due' | 'catch_up' | 'info_missing' | 'doctor_needed'
export type Coverage = 'covered' | 'not_covered' | 'medical_order' | 'unknown'
export type CantonPermission = 'allowed' | 'not_in_list' | 'follow_up_only' | 'below_min_age' | 'uncertain'

export interface CantonResult {
  permission: CantonPermission; canton: string; low_confidence?: boolean
  conflict_note?: string | null; citation: Citation
}

export interface VaccineAnswer {
  vaccine: Vaccine; status: Status; next_date?: string | null; coverage?: Coverage
  canton?: CantonResult | null; may_vaccinate_here?: boolean
  reasons?: Text[]; calculation?: Text[]; citations?: Citation[]
  missing_facts?: string[]; rule_ids?: string[]
}

export interface EvaluateRequest {
  profile: PharmacyProfile; facts: PatientFacts; vaccines?: Vaccine[] | null; today?: string | null
}
export interface EvaluateResponse { answers: VaccineAnswer[]; next_questions: string[]; rules_version: string }

// ---- Counter assistant (assistant/models.py; new endpoints, docs/counter-assistant.md) ----
export interface KnownValues { names?: string[]; dates?: string[]; lots?: string[]; addresses?: string[] }
export interface PrepareRequest {
  question: string; canton?: string | null; facts?: PatientFacts; known?: KnownValues; today?: string | null
}
export interface Redaction { kind: string; start: number; end: number }
/** Privacy layer as applied (docs/counter-assistant.md §3.3): 1 patterns, 2 local detection model, 3 local rewrite. */
export interface Layer { layer: number; name: string; status: 'applied' | 'off' | 'unavailable'; hits?: number }
export interface PrepareResponse {
  route: 'rules' | 'model'; topic?: string | null; vaccines?: Vaccine[]; message: Text
  outgoing_text?: string | null; redactions?: Redaction[]; layers?: Layer[]
  token?: string | null // null = a configured layer could not run: Send is blocked (fail closed)
}
export interface AskResponse { answer: Text; citations: Citation[]; summary?: string | null; model?: string }
export interface SearchResponse { passages: Citation[] }
