# contracts/ — shared data shapes (everyone)

`models.py` is the interface between all four work packages. `examples/` has one
JSON per shape; `tests/test_contracts.py` keeps them valid.

**Changing a shape:** agree it with the team first, then in one change update
`models.py`, `examples/*.json`, `web/src/api/contracts.ts` (or regenerate
`web/src/api/openapi.ts` with `npm run gen:types`), and every caller. Run `pytest -q`.

Key decisions encoded here:
- `YesNoUnknown` everywhere: `"unknown"` makes the engine ask, never guess.
- `Vaccine` enum = the 8 case vaccines; `VACCINE_TABLE_NAMES` maps them to the cantonal table.
- `Text` = template id + params. No free text reaches the user.
- `Citation.doc_id` uses ids from `04_Sources_metadata.xlsx` (D01–D05) and `T01` for the cantonal table.

Settled (WP1, Dec 2026): follow-up facts added to `PatientFacts` (`tbe_exposure`,
`pcv_risk_condition`, `men_risk_condition`, `rsv_high_risk`, `rsv_very_high_risk`,
`wound_clean_superficial`, `birth_date`); `EvaluateResponse.coadministration` added.
`web/src/api/contracts.ts` updated by hand; rerun `npm run gen:types` for `openapi.ts`.
Still open: plan says `okp` vs code `coverage`.
