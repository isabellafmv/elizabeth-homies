// What the result page and the patient sheet say first: the vaccines grouped by what happens
// next (lib/light.ts groupOf), one summary sentence, and the co-administration line for the
// vaccines given today. All from the engine's answer; text only through templates.
import type { Citation, EvaluateResponse, Vaccine, VaccineAnswer } from '../api/contracts'
import type { T } from '../types'
import { GROUPS, groupOf, TODAY, type Group } from './light.ts'

export type Grouped = Record<Group, VaccineAnswer[]>

export function grouped(answers: VaccineAnswer[], requested: Set<Vaccine>): Grouped {
  const out = Object.fromEntries(GROUPS.map((g) => [g, [] as VaccineAnswer[]])) as Grouped
  for (const a of answers) out[groupOf(a, requested.has(a.vaccine))].push(a)
  return out
}

/** "Today possible here: … Later: … from …. Doctor needed: …" Empty parts are left out.
 *  `prefix` picks the pharmacist's (`summary`) or the patient's (`sheet_summary`) wording. */
export function summarySentence(T: T, g: Grouped, prefix: 'summary' | 'sheet_summary'): string {
  const parts: string[] = []
  const names = (as: VaccineAnswer[]) => as.map((a) => a.vaccine)
  if (g.today.length) parts.push(T(`${prefix}_today`, { list: names(g.today) }))
  if (g.later.length) {
    const items = g.later.map((a) => (a.next_date && a.next_date > TODAY
      ? T('summary_later_item', { vaccine: a.vaccine, date: a.next_date })
      : T(`vaccine_${a.vaccine}`)))
    parts.push(T(`${prefix}_later`, { list: items }))
  }
  if (g.doctor.length) parts.push(T(`${prefix}_doctor`, { list: names(g.doctor) }))
  if (g.clarify.length) parts.push(T(`${prefix}_clarify`, { list: names(g.clarify) }))
  if (!parts.length && prefix === 'summary') parts.push(T('summary_none'))
  return parts.join(' ')
}

export interface CoadminLine {
  outcome: 'same_visit_ok' | 'interval_needed' | 'unknown'
  vaccines: Vaccine[]
  citations: Citation[]
}

/** The same-visit answer for the vaccines given today (≥ 2), from EvaluateResponse.coadministration.
 *  One line for all of them when every pair may be given together; otherwise one line per pair,
 *  so a "yes" is never said for a pair the sources don't cover. */
export function coadminLines(res: EvaluateResponse, today: VaccineAnswer[]): CoadminLine[] {
  const now = today.map((a) => a.vaccine)
  if (now.length < 2) return []
  const key = (vs: Vaccine[]) => [...vs].sort().join('+')
  const notes = new Map((res.coadministration ?? [])
    .filter((n) => n.vaccines.every((v) => now.includes(v)))
    .map((n) => [key(n.vaccines), n]))
  const lines: CoadminLine[] = []
  for (let i = 0; i < now.length; i++) {
    for (let j = i + 1; j < now.length; j++) {
      // A pair with no note at all: "I don't know", never yes.
      const n = notes.get(key([now[i], now[j]]))
      lines.push({ outcome: n?.outcome ?? 'unknown', vaccines: [now[i], now[j]], citations: n?.citations ?? [] })
    }
  }
  if (lines.every((l) => l.outcome === 'same_visit_ok')) {
    return [{ outcome: 'same_visit_ok', vaccines: now, citations: unique(lines.flatMap((l) => l.citations)) }]
  }
  return lines
}

function unique(cites: Citation[]): Citation[] {
  const seen = new Set<string>()
  return cites.filter((c) => {
    const k = `${c.doc_id}|${c.page}|${c.quote}`
    if (seen.has(k)) return false
    seen.add(k)
    return true
  })
}
