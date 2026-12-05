// consultOf (src/lib/consult.ts): the self-scan's "see the pharmacist?" from the engine's answer.
// When in doubt it must say "consult"; "none" only when nothing is due, open or unclear.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { HistoryEntry, VaccineAnswer } from '../src/api/contracts.ts'
import { bookletSays, consultOf, type ScanRow } from '../src/lib/consult.ts'

const TODAY = '2026-12-05'
const ans = (vaccine: VaccineAnswer['vaccine'], status: VaccineAnswer['status'], more: Partial<VaccineAnswer> = {}): VaccineAnswer =>
  ({ vaccine, status, ...more }) as VaccineAnswer
const row = (vaccine: HistoryEntry['vaccine'], date: string | null, certain = true): ScanRow =>
  ({ entry: { vaccine, date } as HistoryEntry, certain })
const booklet = [row('dtp', '2020-03-01')]

test('something due now: consult, with the vaccines', () => {
  const c = consultOf([ans('influenza', 'due'), ans('dtp', 'not_due')], booklet, true, TODAY)
  assert.equal(c.verdict, 'consult')
  assert.deepEqual(c.why, ['due'])
  assert.deepEqual(c.due, ['influenza'])
})

test('doctor needed, unclear entry, no age, empty booklet: each one is a reason to consult', () => {
  assert.deepEqual(consultOf([ans('dtp', 'doctor_needed')], booklet, true, TODAY).why, ['doctor'])
  assert.deepEqual(consultOf([ans('dtp', 'not_due')], [row('dtp', null, false)], true, TODAY).why, ['unclear'])
  assert.deepEqual(consultOf([ans('covid19', 'info_missing', { reasons: [{ template: 'history_unclear', params: {} }] })], booklet, true, TODAY).why, ['unclear'])
  assert.deepEqual(consultOf([ans('dtp', 'not_due')], booklet, false, TODAY).why, ['no_age'])
  assert.deepEqual(consultOf([ans('dtp', 'not_due')], [], true, TODAY).why, ['nothing_read'])
})

test('only health questions open: depends, risk facts only, in a fixed order', () => {
  const c = consultOf([
    ans('rsv', 'info_missing', { missing_facts: ['immunodeficiency', 'chronic_illness'] }),
    ans('tbe', 'info_missing', { missing_facts: ['tbe_exposure', 'acute_illness_today', 'immunodeficiency'] }),
    ans('dtp', 'not_due'),
  ], booklet, true, TODAY)
  assert.equal(c.verdict, 'depends')
  assert.deepEqual(c.openFacts, ['immunodeficiency', 'chronic_illness', 'tbe_exposure'])
})

test('missing facts on a not-due answer do not make it "depends"', () => {
  const c = consultOf([ans('dtp', 'not_due', { missing_facts: ['immunodeficiency'] })], booklet, true, TODAY)
  assert.equal(c.verdict, 'none')
})

test('upcoming doses after today, soonest first; today and past dates are not upcoming', () => {
  const c = consultOf([
    ans('tbe', 'not_due', { next_date: '2027-03-01' }),
    ans('herpes_zoster', 'not_due', { next_date: '2026-12-15' }),
    ans('dtp', 'not_due', { next_date: TODAY }),
  ], booklet, true, TODAY)
  assert.equal(c.verdict, 'none')
  assert.deepEqual(c.upcoming.map((u) => u.vaccine), ['herpes_zoster', 'tbe'])
})

test('bookletSays: count, last date, unsure', () => {
  const rows = [row('tbe', '2019-05-01'), row('tbe', '2021-06-01'), row('tbe', null, false), row('dtp', '2020-01-01')]
  assert.deepEqual(bookletSays(rows, 'tbe'), { doses: 3, last: '2021-06-01', unsure: true })
  assert.deepEqual(bookletSays(rows, 'rsv'), { doses: 0, last: null, unsure: false })
})
