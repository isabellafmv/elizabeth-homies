// A calendar entry (iCalendar, RFC 5545) for the next dose, built in the browser.
// Nothing is sent anywhere: the text goes into a downloaded .ics file or straight
// into a QR code, which a phone camera turns into a calendar event offline.
// No imports, so `node --test` can run tests/ics.test.ts on it directly.

export interface IcsEvent {
  /** ISO date of the dose (yyyy-mm-dd). The event is all-day: no time, no time zone. */
  date: string
  /** Short title, e.g. "Shingles vaccine, dose 2". */
  title: string
  /** Optional description, e.g. "Bring your vaccination booklet". */
  description?: string
  /** Text of the reminder the day before, e.g. "Vaccine reminder"; the title if left out. */
  alarmText?: string
  /** Stable id; a random one if left out. */
  uid?: string
  /** Creation time (DTSTAMP); now if left out. */
  stamp?: Date
}

/** Reminder at 09:00 the day before (an all-day event starts at 00:00, 15 h earlier is 09:00 the previous day). */
export const ALARM_TRIGGER = '-PT15H'

/** Byte budget for the QR text: a version 15 QR at error correction M (15 % may be damaged) holds
 *  412 bytes in 77×77 modules, about 0.59 mm a module at 5 cm on paper, which a phone camera reads easily. */
export const QR_MAX_BYTES = 412
export const QR_ECC = 'M'
export const QR_MAX_VERSION = 15

const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/

export function utf8Length(s: string): number {
  return new TextEncoder().encode(s).length
}

/** TEXT value escaping (RFC 5545 §3.3.11): backslash, semicolon, comma, newline. */
export function escapeText(s: string): string {
  return s.replace(/[\\;,]/g, (c) => `\\${c}`).replace(/\r?\n/g, '\\n')
}

/** Fold a content line at 75 octets (RFC 5545 §3.1), never inside a UTF-8 character. */
export function foldLine(line: string): string {
  const parts: string[] = []
  let current = ''
  let size = 0
  for (const ch of line) {
    const n = utf8Length(ch)
    const limit = parts.length === 0 ? 75 : 74 // continuation lines start with a space
    if (size + n > limit) {
      parts.push(current)
      current = ''
      size = 0
    }
    current += ch
    size += n
  }
  parts.push(current)
  return parts.join('\r\n ')
}

function compactDate(iso: string): string {
  const m = ISO_DATE.exec(iso)
  if (!m) throw new Error(`not an ISO date: ${iso}`)
  return `${m[1]}${m[2]}${m[3]}`
}

/** The day after (DTEND of an all-day event is exclusive). */
function nextDay(iso: string): string {
  const d = new Date(`${iso}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + 1)
  return d.toISOString().slice(0, 10)
}

function stampOf(d: Date): string {
  return d.toISOString().replace(/[-:]/g, '').replace(/\.\d+Z$/, 'Z')
}

/** One all-day event with a reminder the day before, as iCalendar text (CRLF line ends). */
export function buildIcs({ date, title, description, alarmText, uid, stamp }: IcsEvent): string {
  const d = compactDate(date)
  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//VN//EN',
    'BEGIN:VEVENT',
    `UID:${uid ?? `${d}-${Math.random().toString(36).slice(2, 8)}`}`,
    `DTSTAMP:${stampOf(stamp ?? new Date())}`,
    `DTSTART;VALUE=DATE:${d}`,
    // Always an end: RFC 5545 would make a date-only event one day long without it, but Android's
    // QR scanner then shows it as lasting until 01.01.1970 (seen on a real phone, 5 Dec 2026).
    `DTEND;VALUE=DATE:${compactDate(nextDay(date))}`,
    `SUMMARY:${escapeText(title)}`,
    ...(description ? [`DESCRIPTION:${escapeText(description)}`] : []),
    'BEGIN:VALARM',
    'ACTION:DISPLAY',
    `TRIGGER:${ALARM_TRIGGER}`,
    `DESCRIPTION:${escapeText(alarmText ?? title)}`, // required for a DISPLAY alarm
    'END:VALARM',
    'END:VEVENT',
    'END:VCALENDAR',
  ]
  return lines.map(foldLine).join('\r\n')
}

/** The same event, short enough for a QR that scans easily from paper.
 *  Drops the description if the text would be longer than QR_MAX_BYTES; null if even the bare event is too long. */
export function buildQrIcs(event: IcsEvent): string | null {
  const full = buildIcs(event)
  if (utf8Length(full) <= QR_MAX_BYTES) return full
  const bare = buildIcs({ ...event, description: undefined })
  return utf8Length(bare) <= QR_MAX_BYTES ? bare : null
}

export function downloadIcs(filename: string, content: string): void {
  const url = URL.createObjectURL(new Blob([content], { type: 'text/calendar' }))
  const a = Object.assign(document.createElement('a'), { href: url, download: filename })
  a.click()
  URL.revokeObjectURL(url)
}
