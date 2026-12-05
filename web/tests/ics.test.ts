// Unit tests for the calendar builder (src/lib/ics.ts): `npm test`.
// Node's own test runner; Node 22.18+ runs the TypeScript directly.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { ALARM_TRIGGER, QR_MAX_BYTES, buildIcs, buildQrIcs, escapeText, foldLine, utf8Length } from '../src/lib/ics.ts'

const STAMP = new Date('2026-12-05T10:00:00Z')
const base = { date: '2027-02-15', title: 'Shingles vaccine, dose 2', description: 'Bring your vaccination booklet', uid: 'u1', stamp: STAMP }
const lines = (ics: string) => ics.split('\r\n')
// Unfold (RFC 5545 §3.1) before reading values.
const unfold = (ics: string) => ics.replace(/\r\n /g, '')

test('date-only all-day event: DTSTART is a DATE, DTEND the next day', () => {
  const l = lines(buildIcs(base))
  assert.ok(l.includes('DTSTART;VALUE=DATE:20270215'))
  assert.ok(l.includes('DTEND;VALUE=DATE:20270216'))
  assert.ok(!l.some((x) => /^DT(START|END).*T\d{6}/.test(x)), 'no time of day, no time zone')
  assert.ok(l.includes('DTSTAMP:20261205T100000Z'))
})

test('DTEND rolls over month and year ends', () => {
  assert.ok(lines(buildIcs({ ...base, date: '2027-02-28' })).includes('DTEND;VALUE=DATE:20270301'))
  assert.ok(lines(buildIcs({ ...base, date: '2026-12-31' })).includes('DTEND;VALUE=DATE:20270101'))
})

test('rejects a date that is not ISO', () => {
  assert.throws(() => buildIcs({ ...base, date: '15.02.2027' }))
})

test('structure: VCALENDAR > VEVENT > VALARM, CRLF line ends', () => {
  const ics = buildIcs(base)
  const l = lines(ics)
  assert.equal(l[0], 'BEGIN:VCALENDAR')
  assert.equal(l.at(-1), 'END:VCALENDAR')
  assert.ok(l.indexOf('BEGIN:VEVENT') < l.indexOf('BEGIN:VALARM'))
  assert.ok(l.indexOf('END:VALARM') < l.indexOf('END:VEVENT'))
  assert.ok(!/[^\r]\n/.test(ics), 'every line ends in CRLF')
  for (const required of ['VERSION:2.0', 'UID:u1']) assert.ok(l.includes(required), required)
})

test('alarm text: its own if given, else the title', () => {
  assert.ok(lines(buildIcs({ ...base, alarmText: 'Vaccine reminder' })).filter((x) => x === 'DESCRIPTION:Vaccine reminder').length === 1)
  assert.ok(unfold(buildIcs(base)).includes('DESCRIPTION:Shingles vaccine\\, dose 2\r\nEND:VALARM'))
})

test('alarm: a display reminder the day before (09:00)', () => {
  const l = lines(buildIcs(base))
  const a = l.slice(l.indexOf('BEGIN:VALARM'), l.indexOf('END:VALARM') + 1)
  assert.ok(a.includes('ACTION:DISPLAY'))
  assert.ok(a.includes(`TRIGGER:${ALARM_TRIGGER}`))
  assert.equal(ALARM_TRIGGER, '-PT15H') // 00:00 of the dose day minus 15 h = 09:00 the day before
  assert.ok(a.some((x) => x.startsWith('DESCRIPTION:')), 'DISPLAY alarms need a DESCRIPTION')
})

test('escaping: backslash, semicolon, comma, newline', () => {
  assert.equal(escapeText('a\\b;c,d\ne'), 'a\\\\b\\;c\\,d\\ne')
  const ics = unfold(buildIcs({ ...base, title: 'Dose 2; bring it, please', description: 'line 1\nline 2' }))
  assert.ok(ics.includes('SUMMARY:Dose 2\\; bring it\\, please'))
  assert.ok(ics.includes('DESCRIPTION:line 1\\nline 2'))
})

test('no description: no DESCRIPTION line in the event (the alarm keeps its own)', () => {
  const l = lines(buildIcs({ ...base, description: undefined }))
  assert.equal(l.filter((x) => x.startsWith('DESCRIPTION:')).length, 1)
})

test('folding: lines at most 75 octets, never inside a UTF-8 character', () => {
  const long = 'Vaccin diphtérie/tétanos/coqueluche, dose 2 – éèàüö '.repeat(3)
  const ics = buildIcs({ ...base, title: long })
  for (const l of lines(ics)) assert.ok(utf8Length(l) <= 75, `${utf8Length(l)}: ${l}`)
  assert.ok(!ics.includes('�'))
  assert.ok(unfold(ics).includes(`SUMMARY:${escapeText(long)}`))
  assert.equal(foldLine('short'), 'short')
})

test('QR text: keeps DTEND (Android reads a missing end as 1970), within the byte budget, description kept', () => {
  const qr = buildQrIcs({ ...base, title: 'RSV vaccine', description: 'Bring it' })!
  assert.ok(lines(qr).includes('DTEND;VALUE=DATE:20270216'))
  assert.ok(qr.includes('DESCRIPTION:Bring it'))
  assert.ok(utf8Length(qr) <= QR_MAX_BYTES)
})

test('QR text: drops the description when it would not fit, null when even the bare event is too long', () => {
  const qr = buildQrIcs({ ...base, description: 'x'.repeat(300) })!
  assert.ok(!qr.includes('xxxx'))
  assert.ok(utf8Length(qr) <= QR_MAX_BYTES)
  assert.equal(buildQrIcs({ ...base, title: 'y'.repeat(300) }), null)
})

// Every real title (8 vaccines × 4 languages, with a two-digit dose) must fit the QR.
test('QR text: every vaccine title in every language fits', () => {
  const vaccines = ['influenza', 'covid19', 'tbe', 'herpes_zoster', 'dtp', 'pneumococcal', 'meningococcal', 'rsv']
  const report: string[] = []
  for (const lang of ['de', 'fr', 'en', 'it']) {
    const dict = JSON.parse(readFileSync(new URL(`../src/i18n/${lang}.json`, import.meta.url), 'utf8')) as Record<string, string>
    for (const v of vaccines) {
      const title = dict.event_title_dose.replace('{vaccine}', dict[`event_${v}`]).replace('{dose}', '10')
      const qr = buildQrIcs({ date: '2027-02-15', title, description: dict.event_description, alarmText: dict.event_alarm, stamp: STAMP })
      assert.ok(qr, `${lang} ${v} does not fit`)
      assert.ok(qr.includes(`DESCRIPTION:${escapeText(dict.event_description)}`), `${lang} ${v}: description dropped`)
      report.push(`${lang} ${v}: ${utf8Length(qr)} B${qr.includes('DESCRIPTION:' + dict.event_description) ? '' : ' (no description)'}`)
    }
  }
  console.log(report.join('\n'))
})
