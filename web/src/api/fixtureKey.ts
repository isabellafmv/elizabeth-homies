// The key a recorded engine answer is stored under (api/fixtures/*.json).
// Must match request_key() in scripts/dump_demo_fixtures.py; tests/test_fixtures.py
// runs both on the same requests. Plain TypeScript with type-only imports, so Node runs it as is.
import type { EvaluateRequest } from './contracts'

export function keyOf(req: EvaluateRequest, keyFacts: string[]): string {
  const f = req.facts as EvaluateRequest['facts'] & Record<string, unknown>
  return [
    req.profile.canton,
    [...(req.vaccines ?? [])].sort().join(','),
    f.age == null ? '' : String(f.age),
    f.birth_date ?? '',
    f.sex ?? 'unknown',
    keyFacts.map((k) => `${k}=${(f[k] as string | undefined) || 'unknown'}`).join(','),
    (f.history ?? []).map((h) => `${h.vaccine}|${h.date ?? ''}|${h.confirmed ? 1 : 0}`).join(','),
    req.today ?? '',
  ].join(';')
}
