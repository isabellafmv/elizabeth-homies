# contracts/ — shared data shapes (everyone)

`models.py` is the interface between all four work packages. `examples/` has one
JSON per shape; `tests/test_contracts.py` keeps them valid.

**Changing a shape:** agree it with the team first, then in one change update
`models.py`, `examples/*.json` and every caller; regenerate the web types with
`cd web && npm run gen:types` (writes `web/src/api/openapi.ts`; `web/src/api/contracts.ts`
only gives the generated types short names) and the mock fixtures with
`python scripts/dump_demo_fixtures.py`. Run `pytest -q` and `npm run build`.

Key decisions encoded here:
- `YesNoUnknown` everywhere: `"unknown"` makes the engine ask, never guess.
- `Vaccine` enum = the 8 case vaccines; `VACCINE_TABLE_NAMES` maps them to the cantonal table.
- `Text` = template id + params. No free text reaches the user.
- `PatientFacts.birth_date` beats `age` when both are given (`engine/facts.py: resolve`);
  `age` stays for manual entry. `sex` (`f`/`m`/`unknown`) only gates the pregnancy question.
- `HistoryEntry.vaccine_code` (e.g. `dT`, `dTpa`, `PCV13`, `PCV20`, `PPV23`) is read where a rule
  needs the type; `None` makes that rule ask. `flags` are reader warnings (e.g. `wrong_page`):
  a flagged entry counts only once confirmed. Both default, so a reader that doesn't set them works.
- One read-confidence threshold: `engine/config.py: MIN_READ_CONFIDENCE` (mirrored in
  `web/src/lib/constants.ts`, checked by `tests/test_contracts.py`).
- `Citation.doc_id` uses ids from `04_Sources_metadata.xlsx` (D01–D05) and `T01` for the cantonal table.

Settled (WP1, Dec 2026, both WP1 branches combined): follow-up facts in `PatientFacts`
(`tbe_exposure`, `pcv_risk_condition`, `men_risk_condition`, `rsv_high_risk`,
`rsv_very_high_risk`, `wound_clean_superficial`), asked only when a rule needs them;
`acute_illness_today` and `previous_severe_reaction` drive hard stops; `EvaluateResponse.coadministration`
(one `CoadminNote` per pair of vaccines due now; unlisted pair → `unknown`).
`web/src/api/contracts.ts` only names the generated types; run `npm run gen:types` after a change.
Settled (Dec 2026, booklet adapter): `POST /read-booklet` returns `BookletRead` = `{person, entries}`.
`BookletPerson` carries only birth date and sex (plus confidence, raw text, flags), never name or address;
like a booklet entry it pre-fills the form only when certain. Example: `examples/booklet_read.json`.
Settled (5 Dec 2026, result clarity): `VaccineAnswer.coverage_note` = `CoverageNote {reason: Text, citations}`,
the coverage as one template sentence with the passages of the rule that decided it (`engine/rules/_coverage.yaml`).
No coverage rule applies, or one can't be decided yet → `unknown`, never "not covered".
Settled (Dec 2026, booklet view): `HistoryEntry.photo/page/row/section` say where the reader found a row
(photo in upload order, 0-based; page `2·photo+1` left / `+2` right; row from the top; printed section). All
optional (`None` = not known), display only: the web app lays the read rows out like the booklet so the
pharmacist can compare them with the physical booklet. No rule reads them.
Settled (5 Dec 2026, patient timeline): `EvaluateResponse.plan` = `list[PlanItem]` from `engine/plan.py`:
`{vaccine, kind (next_dose|booster|seasonal|age_milestone), when, when_precision (now|date|from_date|season|from_age),
window_end, reason: Text (pt_plan_*), note: Text|None, citations}`. Medical rules only (never the canton), sorted by
date, "now" first; `when` is None only for `from_age` (no birth date). Example: `examples/evaluate_response.json`.
Still open: plan says `okp` vs code `coverage`.
