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

Open points to settle at H0 (see thread): plan says `okp` vs code `coverage`;
`risk_conditions[]` vs `chronic_illness`; TBE exposure fact not yet modelled.
