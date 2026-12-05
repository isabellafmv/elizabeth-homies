# engine/ — WP1: medical + insurance rules

**Goal:** given `PatientFacts`, return per vaccine the medical status, next date,
OKP coverage and "Show calculation" steps, each with citations. Deterministic:
no model, no canton logic (that is WP2).

## Files
- `rules/<vaccine>.yaml` — one per vaccine (name = `Vaccine` enum value). Built: `herpes_zoster`, `dtp`,
  `influenza`, `covid19`, `rsv`, `pneumococcal`. Not yet: `tbe`, `meningococcal` (they answer "rules not built").
- `rules/_hard_stops.yaml` — checked before every vaccine (format and modes in the file).
- `rules/_coadministration.yaml` — same-visit pairs; `coadmin.py` looks them up, `api/service.py` adds the answer
  to every pair of vaccines due at this visit. An unlisted pair answers `coadmin_unknown` ("check the product information").
- `evaluate.py` — hard stops → indication → coverage → schedule → pre-vaccination checks.
- `schedules.py` — the schedule types (below), one Python handler each.
- `conditions.py` — condition ops `eq ne gte gt lte lt in`, three-valued (unknown = ask). A condition may name
  `"unknown"` as a value (`{fact: sex, in: [f, unknown]}`) to treat an unknown fact as a match instead of asking.
- `facts.py` — `resolve()` (age from `birth_date` on `today`; birth_date beats a typed-in age), `usable()`
  (a booklet entry counts if dated and read with confidence ≥ `MIN_READ_CONFIDENCE` without reader flags, or confirmed).
  The canton layer uses the same `usable()`.
- `config.py` — `TODAY`, `RULES_VERSION` (bump when rules change), `MIN_READ_CONFIDENCE` (the one threshold).

## How a vaccine is evaluated (`evaluate.py`)
1. **Hard stops**, in file order. `effect: doctor_needed` (default) ends the answer: under 16 (D03 p.3), pregnancy
   (D03 p.4; asked only for sex `f`/`unknown` and age < 55, a stated "yes" always stops), immunodeficiency and no
   record (D03 p.3), anaphylaxis after an earlier vaccination (D01 p.43). `effect: postpone`: severe acute illness
   today (D01 p.43) keeps the medical answer but `may_vaccinate_here` is false. `ask: when_indicated` facts are asked
   only when a dose would be given; `ask: never` acts on a stated "yes" only.
2. **Indications**, top to bottom, first true rule wins; an unknown fact stops and asks. Outcomes:
   `recommended`, `not_recommended`, `check_risk_list` (a risk group the pharmacist confirms against the cited
   list: status `info_missing`, no verdict; we never infer a risk group from `chronic_illness` alone).
3. **Coverage** (OKP), only for `recommended`: first true rule wins, so coverage may differ from the
   recommendation (RSV: recommended, `not_covered`, D05 p.1). An unknown fact leaves `unknown` and asks; no rule
   matching leaves `unknown` (never a silent `not_covered`).
4. **Schedule**: any unreadable or unconfirmed dose of this vaccine → `history_unclear` (ask). Otherwise the
   handler named by `schedule.type`.

## Schedule types (`schedules.py`)
| `type` | For | Keys | Behaviour |
|---|---|---|---|
| `series` (default) | shingles, RSV, pneumococcal | `doses`, `intervals_months`, `citation`, optional `codes` | count doses; next = last + interval. With `codes`, each earlier dose counts by `HistoryEntry.vaccine_code` (PCV20/21 at ≥ 65 completes; PCV13/15/PPV23 → one more dose ≥ 12 months later, D01 p.16). A dose without a known code asks (`history_type_unclear`). |
| `booster_by_age` | dT | `min_doses`, `min_doses_reason`, `min_doses_citations`, `age_rule_citation`, `bands` | fewer than `min_doses` → doctor (D03 p.4). The age **at the last dose** picks a band (D01 p.7): `< 25` → next at 25; 25–64 → +20 years; ≥ 65 → +10 years. With only a typed-in age the age at the dose may be off by one: if that changes the band, it asks for `birth_date`. |
| `seasonal` | influenza, COVID-19 | `season_start {month, day}`, `citation`, `ask_window_days`, optional `min_interval_months` + `min_interval_citation` | season starts 15.10 (D01 p.15/16); a dose this season → next season. A dose up to `ask_window_days` before the start asks (`seasonal_dose_near_start`). COVID-19 also needs 6 months since the last dose (D01 p.16). |

Every step is a `calc_*` template id with params for "Show calculation". Add a schedule type only as a new
handler in `schedules.py` plus `HANDLERS`, never as a rule language.

## Writing a rule
1. Copy the closest file (`herpes_zoster.yaml` for a series, `dtp.yaml`, `influenza.yaml`).
2. Quotes: find the passage in `data/generated/sources.json` (text per page, whitespace-normalised) or grep
   `GSK Data/markdown/`, and copy it exactly; pages are 1-based PDF pages. D01 Impfplan (recommendations,
   intervals), D02 KLV reference (what OKP pays), D03 commentary (medical-order cases), D05 RSV bulletin.
3. New `reason:` / `calc_*` ids → `web/src/i18n/{de,fr,en,it}.json` (`tests/test_i18n.py` checks all four),
   plus `pt_<id>` patient text where it helps.
4. A golden case in `tests/golden/` per rule; then `python scripts/dump_demo_fixtures.py` (mock mode) and `pytest -q`.

## Two kinds of "why" per rule
- `<id>`: for the pharmacist, short and precise ("Gürtelrose-Impfung empfohlen ab 65 Jahren (2 Dosen, Abstand 2 Monate).").
- `pt_<id>`: for the patient, plain language, one or two sentences on why it matters.
Both are fixed text written by the team from the source documents, never generated. The patient text may only say what the cited source supports.

## Still open
- `tbe.yaml`, `meningococcal.yaml` (MenB catch-up until 20 for B5 Morand).
- Post-exposure tetanus (`recent_injury` is asked by no rule yet), live vaccines → medical order (D03 p.4).
- More co-administration pairs, each only with a verbatim passage.
