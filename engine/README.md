# engine/ — WP1: medical + insurance rules

**Goal:** given `PatientFacts`, return per vaccine the medical status, next date,
OKP coverage and "Show calculation" steps, each with citations. Deterministic:
no model, no canton logic (that is WP2).

## Files
- `rules/<vaccine>.yaml` — one per vaccine (name = `Vaccine` enum value). `herpes_zoster.yaml` is the worked example.
- `rules/_hard_stops.yaml` — checked before every vaccine. `effect: doctor_needed` (default) stops the answer; `effect: postpone` (acute illness) keeps it but not today. `ask:` says when an unknown fact is asked (`always`, `when_indicated` = only if a dose would be given, `never`).
- `rules/_patient_info.yaml` — patient sheet text per vaccine (benefit, side effects) and the general OKP passages (cost) with verbatim sources; decides nothing (`engine/patient_info.py`).
- `due_from_age: N` on a `not_recommended` indication: recommended for everyone from age N (same source). The answer then gets reason `due_from_age` (+ the date with a birth date) and what OKP pays at that age (`coverage_from_age_*`, from the coverage rules). Status stays `not_due`, `next_date` empty.
- `rules/_coverage.yaml` — `coverage_note` per answer: the coverage as a template sentence + the deciding rule's passages (covered also cites D02 p.2, no deductible). No rule applies or a fact is unknown → `unknown`, never guessed.
- `rules/_coadministration.yaml` — same-visit pairs with their source (format in the file).
- `coadmin.py` — same-visit answer for every pair of vaccines due now.
- `plan.py` — `upcoming(answers, facts, today)`: the patient's take-home timeline (`EvaluateResponse.plan`, see below).
- `facts.py` — `resolve()`: age from `birth_date` (wins over a typed-in age); `usable()`: a booklet entry counts if dated and read with certainty or confirmed. Shared with the canton layer.
- `evaluate.py` — runs: hard stops → indications (first true wins, unknown fact stops and asks) → coverage → schedule.
- `conditions.py` — condition ops: `eq ne gte gt lte lt in`, three-valued (unknown = ask).
- `config.py` — `TODAY`, `RULES_VERSION` (bump when rules change), `MIN_READ_CONFIDENCE` (0.8, one threshold for engine, canton layer and web).

## Status
All eight vaccines have a rule file. Hard stops: under 16, pregnancy (asked only
for women or unknown sex under 55; a stated "yes" always stops), immunodeficiency,
no record, severe reaction to an earlier dose (doctor; asked only when a dose would
be given), acute illness today (postpone; asked only when a dose would be given). Live vaccine / post-exposure / dT catch-up from
`National_2027` are covered where they apply (see the comment in `_hard_stops.yaml`).
Co-administration: three sourced pairs; every other pair of the eight (all non-live) gets
the general rule of D01 p.43 (same visit possible, different sites, check the product
information); a vaccine outside that list would be "unknown" (never a yes). Returned in `EvaluateResponse.coadministration` and on both cards.
A booklet entry flagged by the reader (`HistoryEntry.flags`, e.g. wrong page) or read
below 0.8 confidence counts only once the pharmacist confirmed it.

## Schedule types (`schedule.type`)
- `series` with `codes` — earlier doses count by type (`HistoryEntry.vaccine_code`):
  pneumococcal PCV20/21 at 65+ = done, PCV13/PCV15/PPV23 = one more dose after 12
  months, a dose without a known type → ask. A PCV20/21 dose before 65 → ask.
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
  immunisation. Team decision (2026-12-05): safe side. A needed injury booster gives
  `doctor_needed` + `medical_order` (refer: wound care and booster at the doctor's),
  with a note that D03 says otherwise.

## Follow-up facts (in `PatientFacts`, asked only when a rule needs them)
`tbe_exposure` (every TBE answer), `pcv_risk_condition`, `men_risk_condition`,
`rsv_high_risk`, `rsv_very_high_risk` (only when `chronic_illness` is yes),
`wound_clean_superficial` (injury 5–10 / 10–20 years after the last dose),
`birth_date` (exact age at a past dose; otherwise the engine works from `age`
and asks only when the answer depends on it). The yes/no facts reach the UI through
`next_questions` (order in `api/service.py`); `birth_date` and `sex` are typed in on
the entry screen, so a missing birth date shows in the card's `missing_facts`.

## Seasons (influenza, COVID-19)
The season starts at mid-October (`window_start`, D01 p.15/16); a dose from then on
counts. No source gives another date, so none is used: a flu dose earlier in the
same year is not counted but shown to the pharmacist (`flu_dose_before_window`);
for COVID-19 the sourced 6-month minimum decides. (An "ask if within N days before
the start" window was considered and not used: it needs a date no source gives.)

## Co-administration
`engine/coadmin.py` returns `EvaluateResponse.coadministration`: sourced pairs from
`_coadministration.yaml` for every pair of vaccines due now: named pair, else general rule (D01 p.43), else "unknown".

## Patient timeline (`plan.py`)
`upcoming()` turns the answers into `PlanItem`s, using only the answers and the same rule files:
- `next_dose`: the open dose of a series, from `next_date` (shingles dose 2 from 15.12.2026); dose number from `calc_last_dose`.
- `booster`: dT from `next_date` (age at the last dose picks 20 or 10 years); TBE every 10 years after a complete series.
- `seasonal`: next season from `window_start` (flu: "from 15 October"; COVID-19 has `window_end: "12-31"`, D01 p.16
  "zwischen Mitte Oktober und Dezember"). Flu has no end in the source, so none is shown. A COVID-19 dose blocked by the
  6-month gap gives `from_date` instead.
- `age_milestone`: a vaccine not recommended today is re-checked with the same indications at each age up to +10
  years, every other fact unchanged (shingles, COVID-19, pneumococcal at 65; RSV at 75). Dated by `birth_date`
  (`from_date`), else `from_age` with `when: null`. A doctor stop or an unknown fact on the way: no item.
- Due today or overdue: one item with `when_precision: now` (Rochat's dT booster since 2024 is "now", not a future
  date). A seasonal vaccine due now also gets next season's window.
- RSV: `schedule.ideal_window` (D05 p.7, mid-October to mid-November) becomes the item's `note`; no answer reads it,
  because D05 allows earlier or later.
Skipped, never guessed: answers with `missing_facts` or `info_missing`, `doctor_needed` (the UI says "ask your
doctor"), a date that needs the exact birth date, anything beyond 10 years, and the dose after one given today
(it depends on the day it is given). Golden cases: `tests/golden/plan_*.yaml` (`expect_plan`, see `tests/test_golden.py`).

## Known gaps
- dTpa for regular contacts of infants under 6 months (needs a fact; not paid by OKP).
- COVID-19 6-month gap counts vaccinations only, not a confirmed infection.
- After the 2027 change, OKP still pays flu only for its listed indications (D02);
  a healthy person under 65 pays the flu shot, at the doctor's or in the pharmacy.
- `chronic_illness` stands for the condition lists of each source (flu, COVID-19);
  the UI should show the list next to the question.

## Writing a rule
1. Copy the closest file (`herpes_zoster.yaml` for a series, `dtp.yaml`, `influenza.yaml`).
2. Quotes: find the passage in `data/generated/sources.json` (text per page, whitespace-normalised) or grep
   `GSK Data/markdown/`, and copy it exactly; pages are 1-based PDF pages. D01 Impfplan (recommendations,
   intervals), D02 KLV reference (what OKP pays), D03 commentary (medical-order cases), D05 RSV bulletin.
3. New `reason:` / `calc_*` ids → `web/src/i18n/{de,fr,en,it}.json` (`tests/test_i18n.py` checks all four),
   plus `pt_<id>` patient text where it helps.
4. A golden case in `tests/golden/` per rule; then `python scripts/dump_demo_fixtures.py` (mock mode) and `pytest -q`.

## Two kinds of "why" per rule
Every `reason:` id gets a text for the pharmacist (`<id>`) in all four
`web/src/i18n/{de,fr,en,it}.json`. It may also get `pt_<id>`: for the patient, plain
language, one or two sentences on why it matters. The patient screen is offered
only when that text exists. Both are fixed text written by the team from the
source documents, never generated; the patient text may only say what the cited
source supports.

If you add a schedule type, keep every step as a `calc_*` template for "Show calculation".
Coverage ≠ recommendation: a coverage rule may have `outcome: not_covered` with
its own `reason` and citations (RSV).

Known trap: B2 Rochat's last dT 07.09.2004 at 45 → booster was due 2024.
GSK example: 55 healthy → shingles not recommended; immunodeficient → doctor needed.
