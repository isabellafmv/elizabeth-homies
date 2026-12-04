// MOCK answers for `npm run dev:mock`, in the real contract's shape, so WP4 can
// build and rehearse the three demo cases before WP1/WP2 have written every rule.
//
// It mirrors api/service.py: hard stops first (engine/rules/_hard_stops.yaml),
// unknown hard-stop facts are asked, may_vaccinate_here = needed + allowed + nothing open.
// The demo answers were worked out by hand from the data pack (stella/DEMO_SCRIPT.md).
// Quotes copied from engine/rules/*.yaml are verbatim (tests/test_quotes.py checks
// those files); every other citation is marked MOCK and is not a quote.
// A typed-in case gets no medical answer here: use the real API (npm run dev).
import type { DemoId } from '../demo'
import type {
  CantonPermission, Citation, Coverage, EvaluateRequest, EvaluateResponse, PatientFacts,
  Status, Text, Vaccine, VaccineAnswer,
} from './contracts'

const ALL: Vaccine[] = ['influenza', 'covid19', 'tbe', 'herpes_zoster', 'dtp', 'pneumococcal', 'meningococcal', 'rsv']
// api/service.py QUESTION_ORDER: hard stops first.
const ORDER = ['age', 'pregnant', 'immunodeficiency', 'has_record', 'chronic_illness',
  'acute_illness_today', 'previous_severe_reaction', 'recent_injury']
const NEEDED: Status[] = ['due', 'booster_due', 'catch_up']

const PLAN = 'Schweizerischer Impfplan 2026'
// Verbatim, from engine/rules/herpes_zoster.yaml and _hard_stops.yaml.
const Q = {
  d01_hz_65: { doc_id: 'D01', page: 15, title: PLAN, quote: 'Immunkompetente Personen im Alter von 65 Jahren und älter: 2 Dosen des adjuvantierten Subunit-Impfstoffs (Shingrix®) zu den Zeitpunkten 0 und 2 Monate.' },
  d01_hz_risk50: { doc_id: 'D01', page: 24, title: PLAN, quote: 'Personen im Alter von ≥ 50 Jahren mit einer aktuellen oder zukünftigen (insbesondere zellulären) Immunschwäche' },
  d02_hz_65: { doc_id: 'D02', page: 19, quote: 'Personen ab 65 Jahren 2 Dosen im Abstand von 2 Monaten' },
  d03_pregnancy: { doc_id: 'D03', page: 4, quote: 'Im Hinblick auf die Kohärenz der Versorgung sollen Impfungen bei Schwangeren ärztlich angeordnet werden.' },
  d03_immunodeficiency: { doc_id: 'D03', page: 3, quote: 'Versicherte mit Immunschwäche (z.B. angeborene Immundefekte oder bei Krankheiten wie Leukämie, Lymphom, oder HIV oder bei immunsuppressiven Therapien wie Chemotherapie).' },
  d03_unknown_status: { doc_id: 'D03', page: 3, quote: 'Versicherte mit unbekanntem Impfstatus: wenn kein Impfausweis oder sonstige Dokumentation vorliegt, benötigt es eine medizinische Abklärung' },
} satisfies Record<string, Citation>

/** Not a quote: where WP1 will cite once the rule exists. */
const mockCite = (doc_id: string, page: number | null, topic: string): Citation =>
  ({ doc_id, page, quote: `MOCK: ${topic} (page reference only, until the rule file exists)` })

const TABLE: Record<Vaccine, string> = {
  influenza: 'Influenza', covid19: 'COVID-19', tbe: 'TBE (FSME)', herpes_zoster: 'Herpes zoster (shingles)',
  dtp: 'Diphtheria-tetanus-pertussis booster (± polio)', pneumococcal: 'Pneumococcal', meningococcal: 'Meningococcal', rsv: 'RSV',
}

const STOPS = [
  { fact: 'pregnant', hit: 'yes', reason: 'stop_pregnancy', cite: Q.d03_pregnancy },
  { fact: 'immunodeficiency', hit: 'yes', reason: 'stop_immunodeficiency', cite: Q.d03_immunodeficiency },
  { fact: 'has_record', hit: 'no', reason: 'stop_unknown_status', cite: Q.d03_unknown_status },
] as const

const txt = (template: string, params: Text['params'] = {}): Text => ({ template, params })

interface Draft {
  status: Status
  next_date?: string | null
  coverage?: Coverage
  permission?: CantonPermission
  reasons: Text[]
  calculation?: Text[]
  citations?: Citation[]
}

function answer(v: Vaccine, canton: string, d: Draft): VaccineAnswer {
  return {
    vaccine: v,
    status: d.status,
    next_date: d.next_date ?? null,
    coverage: d.coverage ?? 'unknown',
    canton: {
      permission: d.permission ?? 'allowed',
      canton,
      low_confidence: false,
      conflict_note: null,
      citation: { doc_id: 'T01', quote: `MOCK: cantonal table row ${canton}|${TABLE[v]}` },
    },
    may_vaccinate_here: false,
    reasons: d.reasons,
    calculation: d.calculation ?? [],
    citations: d.citations ?? [],
    missing_facts: [],
    rule_ids: [`mock.${v}`],
  }
}

interface MockCase {
  extraFacts: string[] // asked after the hard stops
  answers(f: PatientFacts, canton: string): VaccineAnswer[]
}

const CASES: Record<DemoId, MockCase> = {
  // GSK example: 55, ZH, wants flu and shingles. "Allowed together? Covered? In my canton?"
  gsk: {
    extraFacts: ['chronic_illness'],
    answers(f, c) {
      const risk = f.chronic_illness === 'yes'
      return [
        answer('influenza', c, risk
          ? { status: 'due', next_date: '2026-12-05', coverage: 'covered', reasons: [txt('flu_risk_group')],
              calculation: [txt('calc_age', { age: 55 }), txt('calc_flu_risk_yes')],
              citations: [mockCite('D02', 7, 'influenza, risk groups')] }
          : { status: 'not_due', coverage: 'not_covered', reasons: [txt('flu_under65_no_risk')],
              calculation: [txt('calc_age', { age: 55 }), txt('calc_flu_rule')],
              citations: [mockCite('D02', 6, 'influenza coverage'), mockCite('D01', 15, 'influenza recommendation')] }),
        answer('herpes_zoster', c, {
          status: 'not_due', coverage: 'not_covered', reasons: [txt('hz_not_recommended_under65')],
          calculation: [txt('calc_age', { age: 55 }), txt('calc_zoster_rule'), txt('calc_coadmin')],
          citations: [Q.d01_hz_65, Q.d01_hz_risk50, Q.d02_hz_65, mockCite('D01', 43, 'co-administration')],
        }),
      ]
    },
  },

  // Booklet B2 Rochat: 67, NE, French.
  rochat: {
    extraFacts: ['chronic_illness'],
    answers(f, c) {
      const has1977 = (f.history ?? []).some((h) => h.vaccine === 'dtp' && h.date?.startsWith('1977'))
      const risk = f.chronic_illness === 'yes'
      return [
        answer('dtp', c, has1977
          ? { status: 'booster_due', next_date: '2026-12-05', coverage: 'covered', reasons: [txt('dtp_overdue', { date: '2024-09-07' })],
              calculation: [txt('calc_doses_counted', { n: 3 }), txt('calc_last_dose_age', { date: '2004-09-07', age: 45 }),
                txt('calc_dtp_interval_20'), txt('calc_due_since', { date: '2024-09-07' })],
              citations: [mockCite('D01', 15, 'dT booster interval'), mockCite('D02', 4, 'dT coverage')] }
          : { status: 'doctor_needed', coverage: 'medical_order', reasons: [txt('dtp_basic_incomplete')],
              calculation: [txt('calc_doses_counted', { n: 2 }), txt('calc_dtp_catchup')],
              citations: [mockCite('T01', null, 'National_2027 sheet, catch-up of basic dT/polio needs a medical order')] }),
        answer('influenza', c, {
          status: 'due', next_date: '2026-12-05', coverage: 'covered', reasons: [txt('flu_65_season')],
          calculation: [txt('calc_age', { age: 67 }), txt('calc_last_dose', { dose: '2025/26', date: '2025-11-03' }), txt('calc_flu_new_season')],
          citations: [mockCite('D01', 15, 'influenza from 65'), mockCite('D02', 6, 'influenza coverage')],
        }),
        answer('covid19', c, {
          status: 'due', next_date: '2026-12-05', coverage: 'covered', reasons: [txt('covid_65_season')],
          calculation: [txt('calc_age', { age: 67 }), txt('calc_last_dose', { dose: 1, date: '2025-11-03' }), txt('calc_covid_autumn')],
          citations: [mockCite('D01', 8, 'COVID-19 from 65'), mockCite('D02', 17, 'COVID-19 coverage')],
        }),
        // Same templates and quotes the real engine uses (golden case b2_rochat_shingles_dose2_ne).
        answer('herpes_zoster', c, {
          status: 'not_due', next_date: '2026-12-15', coverage: 'covered', reasons: [txt('hz_recommended_65')],
          calculation: [txt('calc_doses_found', { n: 1, needed: 2 }), txt('calc_last_dose', { dose: 1, date: '2026-10-15' }),
            txt('calc_add_interval', { months: 2 }), txt('calc_next_date', { date: '2026-12-15' })],
          citations: [Q.d01_hz_65, Q.d02_hz_65],
        }),
        answer('pneumococcal', c, {
          status: 'due', next_date: '2026-12-05', coverage: 'covered', permission: 'not_in_list',
          reasons: [txt('pneumo_65_not_in_canton', { canton: c })],
          calculation: [txt('calc_age', { age: 67 }), txt('calc_none_recorded'), txt('calc_pneumo_once')],
          citations: [mockCite('D01', 15, 'pneumococcal from 65'), mockCite('D02', 10, 'pneumococcal coverage')],
        }),
        answer('rsv', c, risk
          ? { status: 'due', next_date: '2026-12-05', coverage: 'covered', permission: 'not_in_list',
              reasons: [txt('rsv_65_risk_not_in_canton', { canton: c })],
              calculation: [txt('calc_age', { age: 67 }), txt('calc_rsv_rule')], citations: [mockCite('D05', 6, 'RSV from 65 with high risk')] }
          : { status: 'not_due', permission: 'not_in_list', reasons: [txt('rsv_not_recommended', { age: 67 })],
              calculation: [txt('calc_age', { age: 67 }), txt('calc_rsv_rule')], citations: [mockCite('D05', 6, 'RSV recommendation')] }),
        answer('tbe', c, { status: 'not_due', reasons: [txt('tbe_none_recorded')], calculation: [txt('calc_none_recorded')] }),
        answer('meningococcal', c, { status: 'not_due', permission: 'not_in_list', reasons: [txt('not_indicated_age')] }),
      ]
    },
  },

  // Booklet B5 Morand: 19, VD, French, wants her 2nd MenB dose. Doctor needed: not on VD's list.
  morand: {
    extraFacts: [],
    answers(_f, c) {
      return [
        answer('meningococcal', c, {
          status: 'catch_up', next_date: '2026-12-05', coverage: 'covered', permission: 'not_in_list',
          reasons: [txt('menb_dose2_not_in_canton', { canton: c, date: '2026-10-12' })],
          calculation: [txt('calc_doses_found', { n: 1, needed: 2 }), txt('calc_last_dose', { dose: 1, date: '2026-09-12' }),
            txt('calc_interval_min_months', { months: 1 }), txt('calc_due_since', { date: '2026-10-12' }),
            txt('calc_menb_until_20', { date: '2027-09-30' })],
          citations: [mockCite('D01', 14, 'MenB catch-up'), mockCite('D02', 13, 'MenB coverage')],
        }),
        answer('dtp', c, {
          status: 'not_due', reasons: [txt('dtp_up_to_date', { date: '2032' })],
          calculation: [txt('calc_last_dose_age', { date: '2019-06-04', age: 11 }), txt('calc_dtp_next_25', { year: 2032 })],
          citations: [mockCite('D01', 14, 'dT booster at 25')],
        }),
        answer('influenza', c, {
          status: 'not_due', coverage: 'not_covered', reasons: [txt('flu_under65_no_risk')],
          calculation: [txt('calc_age', { age: 19 }), txt('calc_flu_rule')], citations: [mockCite('D02', 6, 'influenza coverage')],
        }),
      ]
    },
  },
}

/** A typed-in case: hard stops only; recommendation and coverage need the real engine. */
function typedIn(req: EvaluateRequest): VaccineAnswer[] {
  return (req.vaccines?.length ? req.vaccines : ALL).map((v) => ({
    ...answer(v, req.profile.canton, {
      status: 'info_missing', reasons: [txt('engine_pending')], calculation: [txt('calc_engine_pending')],
    }),
    canton: null, // the canton table is not loaded in mock mode
  }))
}

export function mockEvaluate(req: EvaluateRequest, demo: DemoId | null): EvaluateResponse {
  const f = req.facts
  const value = (fact: string) => ((f as Record<string, unknown>)[fact] ?? 'unknown') as string
  const extra = demo ? CASES[demo].extraFacts : []
  let answers = demo ? CASES[demo].answers(f, req.profile.canton) : typedIn(req)
  if (req.vaccines?.length) answers = answers.filter((a) => req.vaccines!.includes(a.vaccine))

  // Hard stops, in file order: a hit sends every vaccine to the doctor.
  const stop = STOPS.find((s) => value(s.fact) === s.hit)
  const missing = stop ? [] : [...STOPS.map((s) => s.fact), ...extra].filter((x) => value(x) === 'unknown')
  if (stop) {
    answers = answers.map((a) => ({
      ...a, status: 'doctor_needed', coverage: 'medical_order', next_date: null,
      reasons: [txt(stop.reason)], calculation: [], citations: [stop.cite], rule_ids: [`mock.${stop.fact}`],
    }))
  }
  answers = answers.map((a) => ({
    ...a,
    missing_facts: missing,
    may_vaccinate_here: NEEDED.includes(a.status) && a.canton?.permission === 'allowed' && missing.length === 0,
  }))
  return { answers, next_questions: ORDER.filter((x) => missing.includes(x)), rules_version: 'mock' }
}
