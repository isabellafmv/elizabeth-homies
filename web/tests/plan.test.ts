// The patient timeline helpers (src/lib/plan.ts) and multi-event calendars (src/lib/ics.ts): `npm test`.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { PlanItem } from '../src/api/contracts.ts'
import { ALARM_SAME_DAY, ALARM_TRIGGER, buildIcsCalendar, QR_MAX_BYTES, utf8Length } from '../src/lib/ics.ts'
import { isDated, longDate, monthDay, planEvent, planQrText, whenLabel } from '../src/lib/plan.ts'

// A stand-in renderer: template id plus params, so the tests don't depend on the wording.
const T = (k: string, p: Record<string, unknown> = {}) => `${k}${Object.keys(p).length ? JSON.stringify(p) : ''}`
const item = (p: Partial<PlanItem>): PlanItem =>
  ({ vaccine: 'influenza', kind: 'seasonal', when: '2027-10-15', when_precision: 'season', window_end: null,
    reason: { template: 'pt_plan_seasonal', params: { vaccine: 'influenza' } }, citations: [], ...p }) as PlanItem

test('dates per locale', () => {
  assert.equal(longDate('de', '2027-10-15'), '15. Oktober 2027')
  assert.equal(longDate('fr', '2027-10-15'), '15 octobre 2027')
  assert.equal(longDate('en', '2027-10-15'), '15 October 2027')
  assert.equal(longDate('it', '2027-10-15'), '15 ottobre 2027')
  assert.equal(monthDay('de', '11-15'), '15. November')
})

test('when: now, date, season with and without an end, from age', () => {
  assert.equal(whenLabel(T, 'de', item({ when_precision: 'now', when: '2026-12-05' })), 'plan_when_now')
  assert.equal(whenLabel(T, 'de', item({ when_precision: 'date', when: '2026-12-15' })), 'plan_when_from{"date":"2026-12-15"}')
  assert.equal(whenLabel(T, 'de', item({})), 'plan_when_season_open{"start":"15. Oktober 2027"}')
  assert.equal(whenLabel(T, 'de', item({ window_end: '2027-12-31' })),
    'plan_when_season{"start":"15. Oktober","end":"31. Dezember 2027"}')
  assert.equal(whenLabel(T, 'de', item({ when: null, when_precision: 'from_age', reason: { template: 'pt_plan_age_milestone', params: { age: 65 } } })),
    'plan_when_from_age{"age":65}')
})

test('only future dates get a calendar entry; "now" and "from age" never do', () => {
  assert.equal(isDated(item({})), true)
  assert.equal(isDated(item({ when_precision: 'now', when: '2026-12-05' })), false)
  assert.equal(isDated(item({ when_precision: 'from_age', when: null })), false)
  assert.equal(planEvent(T, item({ when_precision: 'now', when: '2026-12-05' })), null)
})

test('a season reminds on its first day, a dose the day before', () => {
  assert.equal(planEvent(T, item({}))!.alarmTrigger, ALARM_SAME_DAY)
  const dose = planEvent(T, item({ vaccine: 'herpes_zoster', kind: 'next_dose', when: '2026-12-15', when_precision: 'date',
    reason: { template: 'pt_plan_next_dose', params: { vaccine: 'herpes_zoster', dose: 2 } } }))!
  assert.equal(dose.alarmTrigger, undefined)
  assert.equal(dose.uid, '20261215-hz')
  const ics = buildIcsCalendar([dose, planEvent(T, item({}))!])
  assert.equal(ics.match(/BEGIN:VEVENT/g)!.length, 2)
  assert.equal(ics.match(/BEGIN:VCALENDAR/g)!.length, 1)
  assert.ok(ics.includes(`TRIGGER:${ALARM_TRIGGER}`) && ics.includes(`TRIGGER:${ALARM_SAME_DAY}`))
})

test('every plan QR fits the byte budget', () => {
  for (const v of ['influenza', 'covid19', 'tbe', 'herpes_zoster', 'dtp', 'pneumococcal', 'meningococcal', 'rsv'] as const) {
    const qr = planQrText(T, item({ vaccine: v }))!
    assert.ok(utf8Length(qr) <= QR_MAX_BYTES, `${v}: ${utf8Length(qr)} bytes`)
  }
})
