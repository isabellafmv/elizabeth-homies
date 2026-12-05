// Mock answers for `npm run dev:mock`: RECORDED from the real engine, never written by hand.
//
// scripts/dump_demo_fixtures.py replays the three demo cases (demo_cases.json)
// through api.service.evaluate() along every path the app can take (booklet
// confirm/reject, then yes/no to each next question) and stores the answers in
// fixtures/<case>.json under keyOf(request). So mock mode can only show a verdict
// the engine produced. Anything not recorded (a typed-in case, another canton)
// gets no verdict here: use the real API (npm run dev).
// Regenerate after any rule change: python scripts/dump_demo_fixtures.py
import type { DemoId } from '../demo'
import type { CoadminNote, EvaluateRequest, EvaluateResponse, PlanItem, Vaccine, VaccineAnswer } from './contracts'
import { keyOf } from './fixtureKey'

interface Fixture {
  key_facts: string[]
  rules_version: string
  states: Record<string, { answers: number[]; next_questions: string[]; coadministration?: number[]; plan?: number[] }>
  answers: VaccineAnswer[]
  notes?: CoadminNote[] // co-administration notes, stored once
  plan?: PlanItem[] // patient timeline items, stored once
}

// Only mock builds contain the fixtures: in any other build this is {} and the
// JSON files are not bundled.
const FIXTURES: Record<string, () => Promise<unknown>> =
  import.meta.env.MODE === 'mock' || import.meta.env.VITE_USE_MOCK === '1'
    ? import.meta.glob('./fixtures/*.json', { import: 'default' })
    : {}

const ALL: Vaccine[] = ['influenza', 'covid19', 'tbe', 'herpes_zoster', 'dtp', 'pneumococcal', 'meningococcal', 'rsv']

/** Not recorded: no medical answer, no canton verdict (the canton table is not loaded in mock mode). */
function notRecorded(req: EvaluateRequest): EvaluateResponse {
  const answers: VaccineAnswer[] = (req.vaccines?.length ? req.vaccines : ALL).map((v) => ({
    vaccine: v,
    status: 'info_missing',
    next_date: null,
    coverage: 'unknown',
    canton: null,
    may_vaccinate_here: false,
    reasons: [{ template: 'engine_pending', params: {} }],
    calculation: [{ template: 'calc_engine_pending', params: {} }],
    citations: [],
    missing_facts: [],
    rule_ids: ['mock.not_recorded'],
  }))
  return { answers, next_questions: [], rules_version: 'mock', data_version: 'mock', plan: [] }
}

export async function mockEvaluate(req: EvaluateRequest, demo: DemoId | null): Promise<EvaluateResponse> {
  const load = demo ? FIXTURES[`./fixtures/${demo}.json`] : undefined
  if (!load) return notRecorded(req)
  const fx = (await load()) as Fixture
  const state = fx.states[keyOf(req, fx.key_facts)]
  if (!state) return notRecorded(req)
  return {
    answers: state.answers.map((i) => fx.answers[i]),
    next_questions: state.next_questions,
    coadministration: (state.coadministration ?? []).map((i) => fx.notes![i]),
    plan: (state.plan ?? []).map((i) => fx.plan![i]),
    rules_version: `${fx.rules_version} (recorded)`,
    // Fixtures hold no data version (they must not change with every local rebuild).
    data_version: 'recorded',
  }
}
