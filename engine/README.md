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

## Order of work
influenza → covid19 → dtp → (herpes_zoster done) → tbe → pneumococcal → meningococcal → rsv.
Then remaining hard stops from the `National_2027` sheet (live vaccine, post-exposure,
catch-up of basic dT/polio), then co-administration.

## Writing a rule
1. Copy `rules/herpes_zoster.yaml` to `rules/<vaccine>.yaml`.
2. Quotes: find the passage in `data/generated/sources.json` (text per page, already
   whitespace-normalised) and copy it exactly; page numbers are 1-based PDF pages.
   D01 Impfplan (recommendations, intervals), D02 KLV reference (what OKP pays),
   D03 commentary (medical-order cases), D05 RSV bulletin.
3. New `reason:` / template ids → add to `web/src/i18n/de.json` AND `fr.json`.
4. Add golden cases in `tests/golden/` (see its README for the target list).
5. `pytest -q`.

## Two kinds of "why" per rule
Every `reason:` id gets two texts in `web/src/i18n/{de,fr}.json`:
- `<id>`: for the pharmacist, short and precise ("Gürtelrose-Impfung empfohlen ab 65 Jahren (2 Dosen, Abstand 2 Monate).").
- `pt_<id>`: for the patient, plain language, one or two sentences on why it matters ("Ab 65 steigt das Risiko für Gürtelrose und langanhaltende Nervenschmerzen. Zwei Impfungen schützen gut.").
Both are fixed text written by the team from the source documents, never generated. The patient text may only say what the cited source supports.

## Things the current engine can't express yet (extend `evaluate.py` when needed)
- Boosters by age at the dose (dT: every 20 years 25–64, every 10 from 65) → `booster_due`.
- Seasonal vaccines (influenza, COVID-19): "this season" instead of a dose count.
- Coverage ≠ recommendation (RSV recommended but not covered, D05).
If you add a schedule type, keep every step as a `calc_*` template for "Show calculation".

Known trap: B2 Rochat's last dT 07.09.2004 at 45 → booster was due 2024.
GSK example: 55 healthy → shingles not recommended; immunodeficient → doctor needed.
