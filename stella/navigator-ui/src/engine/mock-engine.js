// MOCK rules engine for the three demo cases.
//
// It implements the evaluate(request) → response contract from stella/CONTRACT.md
// with hand-written answers, so the interface can be built before the real engine
// exists. Each fact below was looked up in the GSK data pack (page numbers are PDF
// pages). The real engine must compute these, not copy them. To switch, replace
// the import in app.js with the real engine; nothing else should change.

import { CANTON_RULES } from './canton-rules.js';
import { VACCINES as VACCINE_IDS } from '../contract.js';

const RULE_NAME = {
  influenza: 'Influenza',
  covid19: 'COVID-19',
  tbe: 'TBE (FSME)',
  herpes_zoster: 'Herpes zoster (shingles)',
  dtp: 'Diphtheria-tetanus-pertussis booster (± polio)',
  pneumococcal: 'Pneumococcal',
  meningococcal: 'Meningococcal',
  rsv: 'RSV',
};

const canton = (c, v) => ({ doc: 'CANTON', ref: `Rules: ${c}|${RULE_NAME[v]}` });
const cantonGeneral = (c) => ({ doc: 'CANTON', ref: `Cantons: ${c}` });
const plan = (page) => ({ doc: 'PLAN', page });
const klv = (page, ref) => ({ doc: 'KLV', page, ref });
const rsv = (page) => ({ doc: 'RSV', page });
const MED_ORDER = { doc: 'KLV_COMMENT', page: 4, ref: '§2.1' };
const t = (key, params = {}) => ({ key, params });

function result(vaccine, fields) {
  return {
    vaccine,
    status: 'grey',
    action: 'none',
    dueDate: null,
    pharmacy: 'allowed',
    doctorNeeded: false,
    coverage: 'not_covered',
    why: null,
    patientWhy: null,
    calculation: [],
    sources: [],
    ...fields,
  };
}

// A hard stop sends every vaccine that would be given to the doctor.
function referAll(results, overrides = {}) {
  return results.map((r) =>
    r.status === 'grey'
      ? r
      : {
          ...r,
          status: 'red',
          action: 'refer_doctor',
          doctorNeeded: true,
          ...(overrides[r.vaccine] || {}),
        },
  );
}

const Q = {
  immuno: { id: 'q_immuno', key: 'q_immuno', hardStop: true, affects: ['*'] },
  pregnant: { id: 'q_pregnant', key: 'q_pregnant', hardStop: true, affects: ['*'] },
  fluRisk: { id: 'q_flu_risk', key: 'q_flu_risk', hardStop: false, affects: ['influenza'] },
  rsvRisk: { id: 'q_rsv_risk', key: 'q_rsv_risk', hardStop: false, affects: ['rsv'] },
  statusUnknown: { id: 'q_status_unknown', key: 'q_status_unknown', hardStop: true, affects: ['*'] },
};

// ---------------------------------------------------------------------------
// Case 1: the GSK example. "Patient, 55, wants flu and shingles today.
// Allowed together? Covered? Can I give it in my canton?" No booklet.
// ---------------------------------------------------------------------------
const gsk = {
  id: 'gsk',
  titleKey: 'case_gsk',
  canton: 'ZH',
  lang: 'de',
  person: { birthDate: '1971-03-10', sex: null },
  requested: ['influenza', 'herpes_zoster'],
  booklet: null,
  questions: [Q.immuno, Q.fluRisk],
  evaluate(a) {
    const flu = a.q_flu_risk
      ? result('influenza', {
          status: 'green',
          action: 'give_today',
          coverage: 'covered',
          why: t('flu_risk_group'),
          patientWhy: t('pt_flu_risk'),
          calculation: [t('calc_age', { age: 55 }), t('calc_flu_risk_yes')],
          sources: [canton('ZH', 'influenza'), klv(7, '§4.6'), klv(8, '§4.6')],
        })
      : result('influenza', {
          status: 'amber',
          action: 'self_pay_possible',
          coverage: 'not_covered',
          why: t('flu_under65_no_risk'),
          patientWhy: t('pt_flu_optional'),
          calculation: [t('calc_age', { age: 55 }), t('calc_flu_rule')],
          sources: [canton('ZH', 'influenza'), klv(6, '§4.6'), klv(7, '§4.6'), plan(15)],
        });

    let zoster = result('herpes_zoster', {
      status: 'amber',
      action: 'self_pay_possible',
      coverage: 'not_covered',
      why: t('zoster_under65'),
      patientWhy: t('pt_zoster_optional'),
      calculation: [t('calc_age', { age: 55 }), t('calc_zoster_rule'), t('calc_coadmin')],
      sources: [canton('ZH', 'herpes_zoster'), plan(15), plan(24), klv(19, '§4.17'), plan(43)],
    });

    let results = [flu, zoster];
    if (a.q_immuno) {
      zoster = {
        ...zoster,
        coverage: 'covered_with_doctor_order',
        why: t('zoster_immuno_50'),
        calculation: [t('calc_age', { age: 55 }), t('calc_zoster_immuno')],
        sources: [plan(24), klv(19, '§4.17'), MED_ORDER, cantonGeneral('ZH')],
      };
      results = referAll([flu, zoster], {
        influenza: {
          coverage: 'covered_with_doctor_order',
          why: t('ref_immuno'),
          sources: [klv(8, '§4.6'), MED_ORDER, cantonGeneral('ZH')],
        },
      });
    }
    return results;
  },
};

// ---------------------------------------------------------------------------
// Case 2: booklet B2 Rochat, Neuchâtel, French. Born 02.08.1959 (67).
// ---------------------------------------------------------------------------
const rochat = {
  id: 'rochat',
  titleKey: 'case_rochat',
  canton: 'NE',
  lang: 'fr',
  person: { birthDate: '1959-08-02', sex: 'm' },
  requested: [],
  booklet: [
    { id: 'b2-dt-1977', vaccine: 'dtp', product: 'rappel Tétanos (recopié)', date: '1977-01-01', datePrecision: 'year',
      confidence: 'uncertain', note: t('entry_copied'), confirmed: null, booklet: { id: 'B2', page: 2 } },
    { id: 'b2-dt-1984', vaccine: 'dtp', product: 'Td', date: '1984-05-14', datePrecision: 'day',
      confidence: 'certain', note: null, confirmed: true, booklet: { id: 'B2', page: 2 } },
    { id: 'b2-dt-2004', vaccine: 'dtp', product: 'Td-pur', date: '2004-09-07', datePrecision: 'day',
      confidence: 'certain', note: null, confirmed: true, booklet: { id: 'B2', page: 2 } },
    { id: 'b2-flu-2024', vaccine: 'influenza', product: 'Vaxigrip Tetra 2024/25', date: '2024-10-21', datePrecision: 'day',
      confidence: 'certain', note: null, confirmed: true, booklet: { id: 'B2', page: 3 } },
    { id: 'b2-flu-2025', vaccine: 'influenza', product: 'Vaxigrip 2025/26', date: '2025-11-03', datePrecision: 'day',
      confidence: 'certain', note: null, confirmed: true, booklet: { id: 'B2', page: 3 } },
    { id: 'b2-covid-2025', vaccine: 'covid19', product: 'Spikevax LP.8.1', date: '2025-11-03', datePrecision: 'day',
      confidence: 'uncertain', note: t('entry_wrong_page', { page: 'Grippe' }), confirmed: null, booklet: { id: 'B2', page: 3 } },
    { id: 'b2-hz-2026', vaccine: 'herpes_zoster', product: 'Shingrix (1re dose)', date: '2026-10-15', datePrecision: 'day',
      confidence: 'certain', note: null, confirmed: true, booklet: { id: 'B2', page: 4 } },
  ],
  questions: [Q.immuno, Q.rsvRisk],
  evaluate(a, history) {
    const has1977 = history.find((h) => h.id === 'b2-dt-1977')?.confirmed !== false;

    const dtp = has1977
      ? result('dtp', {
          status: 'green',
          action: 'give_today',
          dueDate: '2024-09-07',
          coverage: 'covered',
          why: t('dtp_overdue', { date: '2024-09-07' }),
          patientWhy: t('pt_dtp'),
          calculation: [
            t('calc_doses_counted', { n: 3 }),
            t('calc_last_dose_age', { date: '2004-09-07', age: 45 }),
            t('calc_dtp_interval_20'),
            t('calc_due_since', { date: '2024-09-07' }),
          ],
          sources: [canton('NE', 'dtp'), plan(15), klv(4, '§4.1')],
        })
      : result('dtp', {
          status: 'red',
          action: 'refer_doctor',
          doctorNeeded: true,
          coverage: 'covered_with_doctor_order',
          why: t('dtp_basic_incomplete'),
          patientWhy: t('pt_dtp'),
          calculation: [t('calc_doses_counted', { n: 2 }), t('calc_dtp_catchup')],
          sources: [MED_ORDER, klv(4, '§4.1')],
        });

    let results = [
      dtp,
      result('influenza', {
        status: 'green',
        action: 'give_today',
        coverage: 'covered',
        why: t('flu_65_season'),
        patientWhy: t('pt_flu_65'),
        calculation: [t('calc_age', { age: 67 }), t('calc_last_dose', { dose: '2025/26', date: '2025-11-03' }), t('calc_flu_new_season')],
        sources: [canton('NE', 'influenza'), plan(15), klv(6, '§4.6')],
      }),
      result('covid19', {
        status: 'green',
        action: 'give_today',
        coverage: 'covered',
        why: t('covid_65_season'),
        patientWhy: t('pt_covid_65'),
        calculation: [t('calc_age', { age: 67 }), t('calc_last_dose', { dose: '2025', date: '2025-11-03' }), t('calc_covid_autumn')],
        sources: [canton('NE', 'covid19'), plan(8), klv(17, '§4.16')],
      }),
      result('herpes_zoster', {
        status: 'amber',
        action: 'give_from',
        dueDate: '2026-12-15',
        coverage: 'covered',
        why: t('zoster_dose2_not_yet', { date: '2026-12-15' }),
        patientWhy: t('pt_zoster_65'),
        calculation: [
          t('calc_last_dose', { dose: 1, date: '2026-10-15' }),
          t('calc_interval_months', { months: 2 }),
          t('calc_due_from', { date: '2026-12-15' }),
        ],
        sources: [canton('NE', 'herpes_zoster'), plan(15), klv(19, '§4.17')],
      }),
      result('pneumococcal', {
        status: 'red',
        action: 'refer_doctor',
        pharmacy: 'not_in_list',
        doctorNeeded: true,
        coverage: 'covered',
        why: t('pneumo_65_not_in_canton', { canton: 'NE' }),
        patientWhy: t('pt_pneumo_65'),
        calculation: [t('calc_age', { age: 67 }), t('calc_none_recorded'), t('calc_pneumo_once')],
        sources: [plan(15), klv(10, '§4.8'), canton('NE', 'pneumococcal')],
      }),
      a.q_rsv_risk
        ? result('rsv', {
            status: 'red',
            action: 'refer_doctor',
            pharmacy: 'not_in_list',
            doctorNeeded: true,
            coverage: 'covered',
            why: t('rsv_65_risk_not_in_canton', { canton: 'NE' }),
            patientWhy: t('pt_rsv'),
            calculation: [t('calc_age', { age: 67 }), t('calc_rsv_rule')],
            sources: [rsv(6), canton('NE', 'rsv')],
          })
        : result('rsv', {
            pharmacy: 'not_in_list',
            why: t('rsv_not_recommended', { age: 67 }),
            calculation: [t('calc_age', { age: 67 }), t('calc_rsv_rule')],
            sources: [rsv(6)],
          }),
      result('tbe', {
        why: t('tbe_none_recorded'),
        calculation: [t('calc_none_recorded')],
        sources: [canton('NE', 'tbe')],
      }),
      result('meningococcal', {
        pharmacy: 'not_in_list',
        why: t('not_indicated_age'),
        sources: [canton('NE', 'meningococcal')],
      }),
    ];

    if (a.q_immuno) results = referAll(results, {});
    return results;
  },
};

// ---------------------------------------------------------------------------
// Case 3: booklet B5 Morand, Vaud, French. Born 30.09.2007 (19).
// Wants her 2nd Bexsero dose. Doctor needed: meningococcal is not on VD's list.
// ---------------------------------------------------------------------------
const morand = {
  id: 'morand',
  titleKey: 'case_morand',
  canton: 'VD',
  lang: 'fr',
  person: { birthDate: '2007-09-30', sex: 'f' },
  requested: ['meningococcal'],
  booklet: [
    { id: 'b5-dtp-2019', vaccine: 'dtp', product: 'Boostrix dTpa', date: '2019-06-04', datePrecision: 'day',
      confidence: 'certain', note: null, confirmed: true, booklet: { id: 'B5', page: 2 } },
    { id: 'b5-menacwy-2019', vaccine: 'meningococcal', product: 'Menveo ACWY', date: '2019-06-04', datePrecision: 'day',
      confidence: 'certain', note: null, confirmed: true, booklet: { id: 'B5', page: 4 } },
    { id: 'b5-menb-2026', vaccine: 'meningococcal', product: 'Bexsero (1/2)', date: '2026-09-12', datePrecision: 'day',
      confidence: 'certain', note: null, confirmed: true, booklet: { id: 'B5', page: 4 } },
  ],
  questions: [Q.pregnant, Q.immuno],
  evaluate(a) {
    let results = [
      result('meningococcal', {
        status: 'red',
        action: 'refer_doctor',
        dueDate: '2026-10-12',
        pharmacy: 'not_in_list',
        doctorNeeded: true,
        coverage: 'covered',
        why: t('menb_dose2_not_in_canton', { canton: 'VD', date: '2026-10-12' }),
        patientWhy: t('pt_menb'),
        calculation: [
          t('calc_last_dose', { dose: 1, date: '2026-09-12' }),
          t('calc_interval_min_months', { months: 1 }),
          t('calc_due_since', { date: '2026-10-12' }),
          t('calc_menb_until_20', { date: '2027-09-30' }),
        ],
        sources: [plan(14), klv(13, '§4.10'), canton('VD', 'meningococcal')],
      }),
      result('dtp', {
        why: t('dtp_up_to_date', { date: '2032' }),
        calculation: [t('calc_last_dose_age', { date: '2019-06-04', age: 11 }), t('calc_dtp_next_25', { year: 2032 })],
        sources: [plan(14)],
      }),
      result('influenza', {
        status: 'amber',
        action: 'self_pay_possible',
        why: t('flu_under65_no_risk'),
        patientWhy: t('pt_flu_optional'),
        calculation: [t('calc_age', { age: 19 }), t('calc_flu_rule')],
        sources: [canton('VD', 'influenza'), klv(6, '§4.6')],
      }),
    ];

    if (a.q_pregnant || a.q_immuno) results = referAll(results, {});
    return results;
  },
};

export const CASES = [gsk, rochat, morand];

// ---------------------------------------------------------------------------
// Manual entry (counter screen): any canton, age and request.
// Only checks what is pure lookup in the data pack: the cantonal permission
// and minimum age (02_Cantonal_table.xlsx, sheet Rules) and the national hard
// stops (sheet National_2027; KLV commentary §2.1). Recommendation and OKP
// coverage are left to the real engine and shown as "not computed yet".
// ---------------------------------------------------------------------------
const NATIONAL_MIN_AGE = { doc: 'CANTON', ref: 'National_2027: Minimum age' };

function evaluateManual(request) {
  const { canton, person, answers = {} } = request;
  const age = person.age;
  const vaccines = request.requested.length ? request.requested : VACCINE_IDS;

  const questions = [
    person.sex !== 'm' && Q.pregnant,
    Q.immuno,
    !request.booklet && Q.statusUnknown,
  ].filter(Boolean);

  const results = vaccines.map((v) => {
    const rule = CANTON_RULES[canton][v];
    const src = [{ doc: 'CANTON', ref: rule.ref }];
    const calc = [t('calc_age', { age }), t(`calc_canton_${rule.permission}`, { canton })];

    if (rule.permission === 'not_in_list') {
      return result(v, {
        status: 'red', action: 'refer_doctor', pharmacy: 'not_in_list', doctorNeeded: true, coverage: 'unknown',
        why: t('canton_not_in_list', { canton }), calculation: calc, sources: src,
      });
    }
    if (rule.minAge && age < rule.minAge) {
      return result(v, {
        status: 'red', action: 'refer_doctor', pharmacy: rule.permission, doctorNeeded: true, coverage: 'unknown',
        why: t('canton_under_min_age', { canton, minAge: rule.minAge }),
        calculation: [...calc, t('calc_canton_min_age', { minAge: rule.minAge })], sources: src,
      });
    }
    return result(v, {
      status: 'amber', action: 'none', pharmacy: rule.permission, coverage: 'unknown',
      why: t(rule.permission === 'follow_up_only' ? 'canton_follow_up_only' : 'engine_pending'),
      calculation: [...calc, t('calc_engine_pending')], sources: src,
    });
  });

  // Under 16: no pharmacy vaccination anywhere, no questions needed.
  if (age < 16) {
    return {
      questions: [],
      referral: { why: t('ref_under16'), sources: [NATIONAL_MIN_AGE] },
      results: referAll(results, {}),
    };
  }

  const hit = questions.find((q) => answers[q.id] === true);
  return {
    questions: hit ? [] : questions.filter((q) => !(q.id in answers)),
    referral: hit ? { why: t(`ref_${hit.id.slice(2)}`), sources: [MED_ORDER, cantonGeneral(canton)] } : null,
    results: hit ? referAll(results, {}) : results,
  };
}

/**
 * evaluate(request) → response, as in CONTRACT.md.
 * Mock only: request._mockCase picks a demo case; without it the request is
 * treated as a manual entry from the counter screen.
 */
export function evaluate(request) {
  if (!request._mockCase) return evaluateManual(request);
  const c = CASES.find((x) => x.id === request._mockCase);
  const answers = request.answers || {};
  const history = request.history || [];

  const hardStopHit = c.questions.find((q) => q.hardStop && answers[q.id] === true);
  const open = hardStopHit ? [] : c.questions.filter((q) => !(q.id in answers));

  return {
    questions: open,
    referral: hardStopHit
      ? { why: t(`ref_${hardStopHit.id.slice(2)}`), sources: [MED_ORDER, cantonGeneral(request.canton)] }
      : null,
    results: c.evaluate(answers, history),
  };
}
