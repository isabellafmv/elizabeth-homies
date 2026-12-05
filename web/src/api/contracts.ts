// Thin, readable names for the generated API types. No shapes are written here:
// every type comes from src/api/openapi.ts, which `npm run gen:types` generates
// from the FastAPI schema (contracts/models.py, assistant/models.py).
// A contract change reaches the web app only through that command.
import type { components } from './openapi'

type S = components['schemas']

// ---- Evaluate (contracts/models.py) ----
export type Vaccine = S['Vaccine']
export type PharmacyProfile = S['PharmacyProfile']
export type Lang = NonNullable<PharmacyProfile['language']>
export type HistoryEntry = S['HistoryEntry']
export type BookletPerson = S['BookletPerson']
export type BookletRead = S['BookletRead']
export type PatientFacts = S['PatientFacts']
export type YesNoUnknown = NonNullable<PatientFacts['pregnant']>
export type Citation = S['Citation']
export type Text = S['Text']
export type CantonResult = S['CantonResult']
export type CantonPermission = CantonResult['permission']
export type VaccineAnswer = S['VaccineAnswer']
/** Patient sheet section (benefit, side effects, general safety) with its sources. */
export type PatientInfo = S['PatientInfo']
export type Status = VaccineAnswer['status']
export type Coverage = NonNullable<VaccineAnswer['coverage']>
export type EvaluateRequest = S['EvaluateRequest']
export type EvaluateResponse = S['EvaluateResponse']
export type CoadminNote = S['CoadminNote']
export type CoverageNote = S['CoverageNote']
export type PlanItem = S['PlanItem']
export type PlanKind = PlanItem['kind']
export type WhenPrecision = PlanItem['when_precision']

// ---- Counter assistant (assistant/models.py; docs/counter-assistant.md) ----
export type KnownValues = S['KnownValues']
export type PrepareRequest = S['PrepareRequest']
export type Redaction = S['RedactionOut']
/** Privacy layer as applied (docs/counter-assistant.md §3.3): 1 patterns, 2 local detection model, 3 local rewrite. */
export type Layer = S['LayerOut']
export type PrepareResponse = S['PrepareResponse']
export type AskResponse = S['AskResponse']
export type SummaryPart = S['SummaryPart']
/** One row of Impfplan Tabelle 5 in an assistant answer (assistant/risk_table.yaml). */
export type RiskRow = S['RiskRowOut']
export type SearchResponse = S['SearchResponse']
