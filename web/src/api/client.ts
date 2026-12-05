// The only place the web app talks to the backend. Nothing is cached or stored:
// no localStorage, no cookies with patient data.
import type { DemoId } from '../demo'
import { mockAsk, mockPrepare, mockSearch } from './assistantMock'
import type {
  AskResponse, BookletPerson, BookletRead, EvaluateRequest, EvaluateResponse, HistoryEntry, PrepareRequest,
  PrepareResponse, SearchResponse,
} from './contracts'
import { mockEvaluate } from './mock'

// `npm run dev:mock` (vite --mode mock) -> UI works without the Python API.
// VITE_USE_MOCK=1 still works too.
export const USE_MOCK = import.meta.env.MODE === 'mock' || import.meta.env.VITE_USE_MOCK === '1'

/** `demo` only matters in mock mode: it picks the engine answers recorded for that demo case (api/mock.ts). */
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

/** The pharmacy this installation belongs to (set when installing, see web/README.md).
 *  Mock mode: VITE_PHARMACY_CANTON / VITE_PHARMACY_NAME. Nothing is stored in the browser. */
export async function installedPharmacy(): Promise<{ canton: string; name: string } | null> {
  if (USE_MOCK) {
    const canton = (import.meta.env.VITE_PHARMACY_CANTON ?? '').trim().toUpperCase()
    return canton ? { canton, name: (import.meta.env.VITE_PHARMACY_NAME ?? '').trim() } : null
  }
  try {
    const r = await fetch('/api/health')
    if (!r.ok) return null
    const body: { pharmacy?: { canton: string; name: string } | null } = await r.json()
    return body.pharmacy ?? null
  } catch {
    return null // no API: the pharmacist picks the canton
  }
}

/** Photos in upload order (personal-data spread first) -> birth date, sex and booklet rows.
 *  The local reader takes about 20-60 s per photo. A failed read throws: never a partial result. */
export async function readBooklet(pages: File[]): Promise<{ person: BookletPerson | null; entries: HistoryEntry[] }> {
  const form = new FormData()
  pages.forEach((p) => form.append('pages', p))
  const r = await fetch('/api/read-booklet', { method: 'POST', body: form })
  if (!r.ok) throw new Error(`read-booklet failed: ${r.status}`)
  const body: BookletRead = await r.json()
  return { person: body.person ?? null, entries: body.entries ?? [] }
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`/api${path}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!r.ok) throw new Error(`${path} failed: ${r.status}`)
  return r.json()
}

// ---- Counter assistant (docs/counter-assistant.md) -------------------------------
/** Verbatim passages from the public documents. */
export async function assistantSearch(query: string): Promise<SearchResponse> {
  return USE_MOCK ? mockSearch() : post('/assistant/search', { query })
}

/** Routes and scrubs the question on the server; sends nothing to any model. */
export async function assistantPrepare(req: PrepareRequest): Promise<PrepareResponse> {
  return USE_MOCK ? mockPrepare(req) : post('/assistant/prepare', req)
}

/** Only after the pharmacist clicked Send on the preview; token proves it came from prepare. */
export async function assistantAsk(outgoing_text: string, token: string): Promise<AskResponse> {
  return USE_MOCK ? mockAsk() : post('/assistant/ask', { outgoing_text, token })
}
