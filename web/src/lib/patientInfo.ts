// Patient information helpers (components/PatientInfo.tsx): which sources a section cites,
// what the cost section says, and from when a vaccine is due. Display only: every case is an
// engine answer (coverage, reasons) or a fixed passage with its source; nothing decided here.
import type { Citation, PatientInfo, Text, VaccineAnswer } from '../api/contracts'
import type { T } from '../types'

// What OKP pays: the KLV reference document (D02) and the commentary on its medical-order cases (D03).
const COST_DOCS = new Set(['D02', 'D03'])
const KNOWN = new Set(['covered', 'not_covered', 'medical_order'])

/** One "Title, p. 15, 43 · version" per document, pages merged, in order of first use. */
export function sourceLines(T: T, citations: Citation[]): string[] {
  const docs = new Map<string, { c: Citation; pages: number[] }>()
  for (const c of citations) {
    const d = docs.get(c.doc_id) ?? { c, pages: [] }
    if (c.page && !d.pages.includes(c.page)) d.pages.push(c.page)
    docs.set(c.doc_id, d)
  }
  return [...docs.values()].map(({ c, pages }) => {
    const where = pages.length ? T('page_short', { page: pages.sort((a, b) => a - b).join(', ') }) : ''
    const name = [c.title || c.doc_id, where].filter(Boolean).join(', ')
    return c.version ? `${name} · ${c.version}` : name
  })
}

export interface CostSection { texts: Text[]; citations: Citation[] }

/** Cost for this patient, on every vaccine:
 *  1. coverage known today → the engine's coverage note (sentence + passages), else its OKP sources;
 *  2. recommended only from an age (engine reason coverage_from_age_*) → what OKP pays then;
 *  3. otherwise → the general rule (D02 p.2): OKP pays only the cases KLV Art. 12a lists.
 *  Covered (now or later) adds "no deductible, the usual co-payment" (D02 p.2). */
export function costSection(a: VaccineAnswer): CostSection | null {
  const general = (s: PatientInfo['section']) => (a.patient_info ?? []).find((p) => p.section === s)
  const okp = (a.citations ?? []).filter((c) => COST_DOCS.has(c.doc_id))
  const franchise = general('cost_franchise')
  const withFranchise = (texts: Text[], cites: Citation[]): CostSection =>
    franchise ? { texts: [...texts, franchise.text], citations: [...cites, ...(franchise.citations ?? [])] } : { texts, citations: cites }

  // The engine's coverage note (engine/rules/_coverage.yaml): its sentence and its passages
  // (covered already cites the franchise exemption, D02 p.2).
  const note = a.coverage_note
  if (a.coverage && KNOWN.has(a.coverage) && note && (note.citations ?? []).length) {
    return { texts: [{ template: `pt_${note.reason.template}`, params: note.reason.params ?? {} }], citations: note.citations ?? [] }
  }
  if (a.coverage && KNOWN.has(a.coverage) && okp.length) {
    const t = { template: `pt_cost_${a.coverage}`, params: {} }
    return a.coverage === 'covered' ? withFranchise([t], okp) : { texts: [t], citations: okp }
  }
  const later = (a.reasons ?? []).find((r) => r.template.startsWith('coverage_from_age_'))
  if (later && okp.length) {
    const t = { template: `pt_${later.template.replace('coverage_', 'cost_')}`, params: later.params ?? {} }
    return later.template.endsWith('_covered') && !later.template.endsWith('_not_covered')
      ? withFranchise([t], okp) : { texts: [t], citations: okp }
  }
  const rule = general('cost_rule')
  return rule ? { texts: [rule.text], citations: rule.citations ?? [] } : null
}

/** "Due from 65" / "Due from 05.03.2036 (at 65)" when the engine says it is recommended only from an age. */
export function dueFrom(a: VaccineAnswer): Text | null {
  const r = (a.reasons ?? []).find((x) => x.template === 'due_from_age')
  if (!r || a.status !== 'not_due') return null
  return { template: r.params?.date ? 'pt_status_due_from_date' : 'pt_status_due_from_age', params: r.params ?? {} }
}

/** Not due and the engine found no recommendation: a recommended vaccine always gets a coverage
 *  (engine/evaluate.py, step 3), so `unknown` here means the indication was not_recommended. */
export function notRecommended(a: VaccineAnswer): boolean {
  return a.status === 'not_due' && (!a.coverage || a.coverage === 'unknown') && !a.next_date
}

/** True when there is at least one section to show. */
export function hasPatientInfo(a: VaccineAnswer): boolean {
  return (a.patient_info ?? []).some((p) => p.section === 'benefit' || p.section === 'side_effects') || costSection(a) !== null
}
