// Patient information helpers (components/PatientInfo.tsx): which sources a section cites,
// and whether a card has anything to show. Display only; the engine decides nothing here.
import type { Citation, VaccineAnswer } from '../api/contracts'
import type { T } from '../types'

// What OKP pays: the KLV reference document (D02) and the commentary on its medical-order cases (D03).
const COST_DOCS = new Set(['D02', 'D03'])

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

/** The answer's OKP sources, when its coverage is known; none → no cost section. */
export function costCitations(a: VaccineAnswer): Citation[] {
  if (!a.coverage || a.coverage === 'unknown') return []
  return (a.citations ?? []).filter((c) => COST_DOCS.has(c.doc_id))
}

/** True when there is at least one section to show. */
export function hasPatientInfo(a: VaccineAnswer): boolean {
  return (a.patient_info ?? []).length > 0 || costCitations(a).length > 0
}
