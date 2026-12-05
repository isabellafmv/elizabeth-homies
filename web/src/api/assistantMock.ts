// MOCK answers for the assistant panel in `npm run dev:mock` (no server, no scrubber).
// Quotes are verbatim from engine/rules/*.yaml (tests/test_quotes.py checks them there).
// The real routing, scrubbing and summary validation live in assistant/ (Python): use `npm run dev` to try them.
import type { AskResponse, Citation, PrepareRequest, PrepareResponse, SearchResponse } from './contracts'

const PASSAGES: Citation[] = [
  { doc_id: 'D01', page: 15, title: 'Schweizerischer Impfplan 2026', version: 'Stand Februar 2026',
    quote: 'Immunkompetente Personen im Alter von 65 Jahren und älter: 2 Dosen des adjuvantierten Subunit-Impfstoffs (Shingrix®) zu den Zeitpunkten 0 und 2 Monate.' },
  { doc_id: 'D03', page: 4, version: 'Amendment of 09.06.2026, published 24.06.2026',
    quote: 'Im Hinblick auf die Kohärenz der Versorgung sollen Impfungen bei Schwangeren ärztlich angeordnet werden.' },
]

const RULE = /darf ich|puis-je|may i|posso|wann|quand|when|quando|zusammen|ensemble|together|insieme/i

export const mockSearch = async (): Promise<SearchResponse> => ({ passages: PASSAGES })

export async function mockPrepare(req: PrepareRequest): Promise<PrepareResponse> {
  if (RULE.test(req.question)) {
    return { route: 'rules', topic: 'permission', message: { template: 'assistant_rules_permission' } }
  }
  const text = `Question: ${req.question}`
  return { route: 'model', message: { template: 'assistant_preview_ready', params: { n: 0 } },
    outgoing_text: text, redactions: [], token: 'mock',
    layers: [{ layer: 1, name: 'patterns', status: 'off' }, { layer: 2, name: 'none', status: 'off' }, { layer: 3, name: 'none', status: 'off' }] }
}

// One canned summary in the shape the server lets through: every sentence cites a passage.
const SUMMARY = 'Für immunkompetente Personen ab 65 Jahren sieht der Impfplan 2 Dosen im Abstand von 2 Monaten vor [P1]. '
  + 'Impfungen bei Schwangeren sollen ärztlich angeordnet werden [P2].'

export const mockAsk = async (): Promise<AskResponse> => ({
  answer: { template: 'assistant_answer_passages', params: { n: PASSAGES.length } }, citations: PASSAGES,
  summary: SUMMARY, model: 'mock (canned summary)',
})
