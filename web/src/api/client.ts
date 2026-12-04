// The only place the web app talks to the backend. Nothing is cached or stored:
// no localStorage, no cookies with patient data.
import type { DemoId } from '../demo'
import type { EvaluateRequest, EvaluateResponse, HistoryEntry } from './contracts'
import { mockEvaluate } from './mock'

// `npm run dev:mock` (vite --mode mock) -> UI works without the Python API.
// VITE_USE_MOCK=1 still works too.
export const USE_MOCK = import.meta.env.MODE === 'mock' || import.meta.env.VITE_USE_MOCK === '1'

/** `demo` only matters in mock mode: it picks the hand-written demo answers. */
export async function evaluate(req: EvaluateRequest, demo: DemoId | null = null): Promise<EvaluateResponse> {
  if (USE_MOCK) return mockEvaluate(req, demo)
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
