// A QR code drawn as one SVG path, built in the browser by uqr (MIT, no dependencies,
// no network). It holds the calendar text itself, never a link.
import { useMemo } from 'react'
import { encode } from 'uqr'
import { QR_ECC, QR_MAX_VERSION } from '../lib/ics'

export function QrCode({ text, label, size = '4.5cm' }: { text: string; label: string; size?: string }) {
  const { d, n } = useMemo(() => {
    const qr = encode(text, { ecc: QR_ECC, maxVersion: QR_MAX_VERSION, border: 4 })
    let path = ''
    qr.data.forEach((row, y) => row.forEach((dark, x) => { if (dark) path += `M${x} ${y}h1v1h-1z` }))
    return { d: path, n: qr.size }
  }, [text])
  return (
    <svg className="qr" viewBox={`0 0 ${n} ${n}`} width={size} height={size} role="img" aria-label={label}
      shapeRendering="crispEdges" xmlns="http://www.w3.org/2000/svg">
      <rect width={n} height={n} fill="#fff" />
      <path d={d} fill="#000" />
    </svg>
  )
}
