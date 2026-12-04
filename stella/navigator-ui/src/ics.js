// Builds a calendar file (.ics) for the next dose, created on the device.
// Nothing is sent anywhere. A QR code with the same content is a bonus (TODO).

export function buildIcs({ date, title, description }) {
  const d = date.replaceAll('-', '');
  const stamp = new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d+Z$/, 'Z');
  const esc = (s) => s.replace(/[\\;,]/g, (c) => `\\${c}`).replace(/\n/g, '\\n');
  return [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//elizabeth-homies//Vaccine Navigator//EN',
    'BEGIN:VEVENT',
    `UID:${d}-${Math.random().toString(36).slice(2)}@vaccine-navigator`,
    `DTSTAMP:${stamp}`,
    `DTSTART;VALUE=DATE:${d}`,
    `SUMMARY:${esc(title)}`,
    `DESCRIPTION:${esc(description)}`,
    'END:VEVENT',
    'END:VCALENDAR',
  ].join('\r\n');
}

export function downloadIcs(filename, content) {
  const url = URL.createObjectURL(new Blob([content], { type: 'text/calendar' }));
  const a = Object.assign(document.createElement('a'), { href: url, download: filename });
  a.click();
  URL.revokeObjectURL(url);
}
