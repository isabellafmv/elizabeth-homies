# engine/ — WP1: medical + insurance rules

**Goal:** given `PatientFacts`, return per vaccine the medical status, next date,
OKP coverage and "Show calculation" steps, each with citations. Deterministic:
no model, no canton logic (that is WP2).

## Files
- `rules/<vaccine>.yaml` — one per vaccine (name = `Vaccine` enum value). `herpes_zoster.yaml` is the worked example.
- `rules/_hard_stops.yaml` — checked before every vaccine; match → `doctor_needed` + `medical_order`.
- `rules/_coadministration.yaml` — same-visit pairs (format in the file; not wired into `evaluate.py` yet).
- `evaluate.py` — runs: hard stops → indications (first true wins, unknown fact stops and asks) → coverage → schedule.
- `conditions.py` — condition ops: `eq ne gte gt lte lt in`, three-valued (unknown = ask).
- `config.py` — `TODAY`, `RULES_VERSION` (bump when rules change).

## Status
All eight vaccines have a rule file. Hard stops: under 16, pregnancy,
immunodeficiency, no record. Live vaccine / post-exposure / dT catch-up from
`National_2027` are covered where they apply (see the comment in `_hard_stops.yaml`).
Co-administration: three sourced pairs, returned in `EvaluateResponse.coadministration`.

## Schedule types (`schedule.type`)
- `series` — `doses`, `intervals_months` (before dose n+1), optional
  `booster_every_years` (TBE), `ignore_products` (Zostavax for shingles, Bexsero
  for the ACWY answer), `complete: {reason, citations}` (note when the series is done).
- `seasonal` — influenza, COVID-19: one dose per season from `window_start`
  (mid-October), optional `min_months_since_last` (COVID-19: 6), optional
  `dose_before_window` note (see Seasons).
- `booster` — dT: needs `min_doses` (3) or it is a catch-up → doctor; the age AT
  the last dose picks the interval from `bands`. `fixed_age_dose`: at 25 a dTpa
  dose is due if the last tetanus dose is ≥ 2 years ago, whatever the interval says. Without a birth date the age at a
  dose is one of two values; if the answer depends on which, it asks for `birth_date`.
- `multi` — several series in one answer (meningococcal ACWY + B). Each series
  lists the `products` that count for it; an entry matching none makes the answer
  ask. The most actionable series status wins.
- An indication can have its own `schedule` (meningococcal risk groups: 2 + 2 doses,
  booster every 5 years).
- `injury:` block (dT only) — tetanus after injury by age today and wound type.
  The official sources contradict each other on coverage: D02 p.4 says "nach
  ärztlicher Anordnung", D03 p.4 allows pharmacists after complete basic
  immunisation. Coverage is `unknown` and the answer says there is a contradiction
  in the data and shows both options (no clear answer is given).

## Follow-up facts (in `PatientFacts`, asked only when a rule needs them)
`tbe_exposure` (every TBE answer), `pcv_risk_condition`, `men_risk_condition`,
`rsv_high_risk`, `rsv_very_high_risk` (only when `chronic_illness` is yes),
`wound_clean_superficial` (injury 5–10 / 10–20 years after the last dose),
`birth_date` (exact age at a past dT dose; otherwise the engine works from `age`
and asks only when the answer depends on it). They reach the UI through
`next_questions` (order in `api/service.py`).

## Seasons (influenza, COVID-19)
The season starts at mid-October (`window_start`, D01 p.15/16); a dose from then on
counts. No source gives another date, so none is used: a flu dose earlier in the
same year is not counted but shown to the pharmacist (`flu_dose_before_window`);
for COVID-19 the sourced 6-month minimum decides.

## Co-administration
`engine/coadmin.py` returns `EvaluateResponse.coadministration`: sourced pairs from
`_coadministration.yaml` whose vaccines are both due now. Unlisted pair = no note.

## Known gaps
- dTpa for regular contacts of infants under 6 months (needs a fact; not paid by OKP).
- Pneumococcal after PCV13/PCV15: flagged for the pharmacist to check the product.
- COVID-19 6-month gap counts vaccinations only, not a confirmed infection.
- After the 2027 change, OKP still pays flu only for its listed indications (D02);
  a healthy person under 65 pays the flu shot, at the doctor's or in the pharmacy.
- `chronic_illness` stands for the condition lists of each source (flu, COVID-19);
  the UI should show the list next to the question.

## Writing a rule
1. Copy `rules/herpes_zoster.yaml` to `rules/<vaccine>.yaml`.
2. Quotes: find the passage in `data/generated/sources.json` (text per page, already
   whitespace-normalised) and copy it exactly; page numbers are 1-based PDF pages.
   D01 Impfplan (recommendations, intervals), D02 KLV reference (what OKP pays),
   D03 commentary (medical-order cases), D05 RSV bulletin.
3. New `reason:` / template ids → add to `web/src/i18n/de.json` AND `fr.json`.
4. Add golden cases in `tests/golden/` (see its README for the target list).
5. `pytest -q`.

If you add a schedule type, keep every step as a `calc_*` template for "Show calculation".
Coverage ≠ recommendation: a coverage rule may have `outcome: not_covered` with
its own `reason` and citations (RSV).

Known trap: B2 Rochat's last dT 07.09.2004 at 45 → booster was due 2024.
GSK example: 55 healthy → shingles not recommended; immunodeficient → doctor needed.
