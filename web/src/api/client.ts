// The only place the web app talks to the backend. Nothing is cached or stored:
// no localStorage, no cookies with patient data.
import type { EvaluateRequest, EvaluateResponse, HistoryEntry } from './contracts'
import mockResponse from '../../../contracts/examples/evaluate_response.json'

// VITE_USE_MOCK=1 npm run dev  -> UI works without the Python API (WP4 at H0).
const USE_MOCK = import.meta.env.VITE_USE_MOCK === '1'

export async function evaluate(req: EvaluateRequest): Promise<EvaluateResponse> {
  if (USE_MOCK) return mockResponse as EvaluateResponse
  const r = await fetch('/api/evaluate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
  })
  if (!r.ok) throw new Error(`evaluate failed: ${r.status}`)
  return r.json()
}

export async function readBooklet(pages: File[]): Promise<HistoryEntry[]> {
  const form = new FormData()
  pages.forEach((p) => form.append('pages', p))
  const r = await fetch('/api/read-booklet', { method: 'POST', body: form })
  if (!r.ok) throw new Error(`read-booklet failed: ${r.status}`)
  return r.json()
}
