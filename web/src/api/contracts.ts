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
}

export interface PatientFacts {
  age?: number | null
  has_record?: YesNoUnknown
  pregnant?: YesNoUnknown
  immunodeficiency?: YesNoUnknown
  chronic_illness?: YesNoUnknown
  acute_illness_today?: YesNoUnknown
  previous_severe_reaction?: YesNoUnknown
  recent_injury?: YesNoUnknown
  wound_clean_superficial?: YesNoUnknown
  tbe_exposure?: YesNoUnknown
  pcv_risk_condition?: YesNoUnknown
  men_risk_condition?: YesNoUnknown
  rsv_high_risk?: YesNoUnknown
  rsv_very_high_risk?: YesNoUnknown
  birth_date?: string | null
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
export interface CoadminNote {
  vaccines: Vaccine[]; outcome: 'same_visit_ok' | 'interval_needed' | 'unknown'
  reason: Text; citations?: Citation[]
}
export interface EvaluateResponse {
  answers: VaccineAnswer[]; next_questions: string[]; rules_version: string
  coadministration?: CoadminNote[]
}
