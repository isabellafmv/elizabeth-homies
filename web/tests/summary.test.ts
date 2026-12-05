// groupOf (src/lib/light.ts) and the summary / co-administration line (src/lib/summary.ts).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { EvaluateResponse, VaccineAnswer } from '../src/api/contracts.ts'
import { groupOf } from '../src/lib/light.ts'
import { coadminLines, grouped, summarySentence } from '../src/lib/summary.ts'

const ZH = { permission: 'allowed', canton: 'ZH', low_confidence: false, citation: { doc_id: 'T01', quote: 'x' } } as const
const ans = (p: Partial<VaccineAnswer>): VaccineAnswer =>
  ({ vaccine: 'influenza', status: 'due', coverage: 'covered', may_vaccinate_here: true, canton: ZH, missing_facts: [], ...p }) as VaccineAnswer
const res = (notes: EvaluateResponse['coadministration']): EvaluateResponse =>
  ({ answers: [], next_questions: [], rules_version: 'x', data_version: 'x', coadministration: notes }) as EvaluateResponse
const cite = { doc_id: 'D01', page: 43, quote: 'q' }

test('groupOf: today, later, doctor, clarify, nothing', () => {
  assert.equal(groupOf(ans({})), 'today')
  assert.equal(groupOf(ans({ coverage: 'not_covered' })), 'today') // amber, still today
  assert.equal(groupOf(ans({ status: 'doctor_needed' })), 'doctor')
  assert.equal(groupOf(ans({ canton: { ...ZH, permission: 'not_in_list' } })), 'doctor')
  assert.equal(groupOf(ans({ status: 'info_missing', may_vaccinate_here: false })), 'clarify')
  assert.equal(groupOf(ans({ missing_facts: ['birth_date'], may_vaccinate_here: false })), 'clarify')
  // due, allowed, nothing open, still not today: postponed (acute illness)
  assert.equal(groupOf(ans({ may_vaccinate_here: false })), 'later')
  assert.equal(groupOf(ans({ status: 'not_due', next_date: '2026-12-15', may_vaccinate_here: false })), 'later')
  assert.equal(groupOf(ans({ status: 'not_due', may_vaccinate_here: false })), 'nothing')
})

test('co-administration: one line when every pair is fine, the source kept', () => {
  const today = [ans({}), ans({ vaccine: 'herpes_zoster' })]
  const lines = coadminLines(res([{ vaccines: ['influenza', 'herpes_zoster'], outcome: 'same_visit_ok', reason: { template: 'coadmin_flu_hz' }, citations: [cite] }]), today)
  assert.deepEqual(lines, [{ outcome: 'same_visit_ok', vaccines: ['influenza', 'herpes_zoster'], citations: [cite] }])
})

test('co-administration: a pair without a note is "unknown", never yes; one vaccine → no line', () => {
  const today = [ans({}), ans({ vaccine: 'herpes_zoster' }), ans({ vaccine: 'covid19' })]
  const lines = coadminLines(res([{ vaccines: ['influenza', 'herpes_zoster'], outcome: 'same_visit_ok', reason: { template: 'x' }, citations: [] }]), today)
  assert.equal(lines.length, 3)
  assert.deepEqual(lines.filter((l) => l.outcome === 'unknown').map((l) => l.vaccines), [['influenza', 'covid19'], ['herpes_zoster', 'covid19']])
  assert.deepEqual(coadminLines(res([]), [ans({})]), [])
})

test('summary sentence: parts in order, empty parts left out', () => {
  const T = (k: string, p: Record<string, unknown> = {}) => `${k}${JSON.stringify(p)}`
  const g = grouped([ans({}), ans({ vaccine: 'herpes_zoster', status: 'not_due', next_date: '2026-12-15', may_vaccinate_here: false }),
    ans({ vaccine: 'pneumococcal', status: 'doctor_needed' })], new Set())
  const s = summarySentence(T, g, 'summary')
  assert.ok(s.startsWith('summary_today{"list":["influenza"]}'))
  assert.ok(s.includes('summary_later'))
  assert.ok(s.includes('summary_doctor{"list":["pneumococcal"]}'))
  assert.ok(!s.includes('summary_clarify'))
  assert.equal(summarySentence(T, grouped([], new Set()), 'summary'), 'summary_none{}')
})
