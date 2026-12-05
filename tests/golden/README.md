# Golden cases

One YAML per case: `request` (an `EvaluateRequest`) and `expect` (only the
fields you list are checked; dotted paths like `canton.permission` work, a path
through a list maps over it, `{contains: x}` / `{excludes: x}` check list membership).
The whole request runs through `api.service.evaluate()`, as in the app, so
co-administration answers are checked too.
Name files `<source>_<what>.yaml`. Add a case for every rule you write.

✓ = file exists. 41 case files.

| Case | File | Source | Owner |
|---|---|---|---|
| ✓ GSK 55 healthy, ZH, shingles → not recommended | `gsk_example_55_healthy_zh` | GSK deck, D01 p.15 | WP1 |
| ✓ GSK 55 immunodeficient, ZH → doctor needed | `gsk_example_55_immunodeficient_zh` | D01 p.24, D03 p.3 | WP1 |
| ✓ GSK 55 healthy, ZH, influenza → not recommended (no risk factor) | `gsk_example_55_healthy_flu_zh` | D01 p.15, D02 p.6 | WP1 |
| ✓ Facts missing → asks, never guesses | `unknown_immunity_asks` | — | WP1 |
| ✓ birth_date beats a typed-in age | `birth_date_overrides_age` | contracts | WP1 |
| ✓ B2 Rochat NE, Shingrix dose 2 from 15.12.2026 | `b2_rochat_shingles_dose2_ne` | B2, D01 p.15 | WP1 |
| ✓ B2 Rochat dT: last 07.09.2004 at 45 → booster overdue since 2024 | `b2_rochat_dtp_overdue_ne` | B2, D01 p.7/15 | WP1 |
| ✓ B2 Rochat dT with the 1977 entry unconfirmed → asks | `b2_rochat_dtp_unconfirmed_asks` | B2 | WP1 |
| ✓ dT at 65+: 10-year interval | `dtp_65plus_10_years` | D01 p.7/15 | WP1 |
| ✓ dT, only age known, dose on the 64/65 edge → asks birth date | `dtp_age_at_dose_unclear_asks_birth_date` | D01 p.7 | WP1 |
| ✓ dT < 3 documented doses → doctor (catch-up) | `dtp_basic_incomplete_doctor` | D01 p.15, D03 p.4 | WP1 |
| ✓ B2 Rochat flu + COVID-19 from last season → due this season | `b2_rochat_flu_covid_new_season` | D01 p.15/16 | WP1 |
| ✓ Flu dose this season → next season | `flu_dose_this_season_not_due` | D01 p.15 | WP1 |
| ✓ Flu dose just before season start → asks | `flu_dose_before_season_asks` | D01 p.15 | WP1 |
| ✓ COVID-19 6-month minimum interval | `covid_min_interval_6_months` | D01 p.16 | WP1 |
| ✓ RSV 75+: recommended but not covered | `rsv_75_recommended_not_covered` | D05 p.1/6 | WP1 |
| ✓ RSV with chronic illness → check risk list, no verdict | `rsv_chronic_illness_checks_list` | D05 p.6 | WP1 |
| ✓ Pneumococcal: PPV23 only → one PCV dose (vaccine_code) | `pneumo_ppv23_then_pcv` | D01 p.16 | WP1 |
| ✓ Pneumococcal: dose without type → asks | `pneumo_type_missing_asks` | D01 p.16 | WP1 |
| ✓ Pneumococcal: PCV20 at 66 → complete | `pneumo_pcv20_at_66_complete` | D01 p.16 | WP1 |
| ✓ Pregnant → doctor needed (every vaccine) | `pregnancy_yes_doctor` | D03 p.4 | WP1 |
| ✓ Pregnancy not asked: man / woman ≥ 55 | `pregnancy_not_asked_male`, `pregnancy_not_asked_female_60` | D03 p.4 | WP1 |
| ✓ Pregnancy asked: woman < 55 / sex unknown | `pregnancy_asked_female_under55`, `pregnancy_asked_sex_unknown` | D03 p.4 | WP1 |
| ✓ Severe reaction to an earlier vaccination → doctor | `severe_reaction_doctor` | D01 p.43 | WP1 |
| ✓ Acute illness today → postpone, never "may vaccinate" | `acute_illness_postpone` | D01 p.43 | WP1 |
| ✓ Pre-vaccination checks not asked when nothing is due | `checks_not_asked_when_not_due` | D01 p.43 | WP1 |
| ✓ Under 16 → doctor | `under16_doctor` | D03 p.3 | WP1 |
| ✓ Flu + shingles same visit → co-administration answer | `coadmin_flu_shingles_same_visit` | D01 p.43 | WP1 |
| ✓ Unlisted pair → "check the product information" | `coadmin_unlisted_pair_unknown` | — | WP1 |
| No booklet, unknown status → doctor needed | (covered by `stop.no_record`; no own case yet) | D03 p.3 | WP1 |
| Post-exposure tetanus after injury | | D03 p.4 | WP1 |
| Live vaccine → medical order | | D03 p.4 | WP1 |
| B5 Morand MenB dose 2 (needs `meningococcal.yaml`) | | D01 | WP1 |
| B1 Meier TBE: duplicate lot VR2Q41 → confirm | | B1 | WP3 |
| B1 Meier dates "3.4.15", "19/1/16" parsed | (`tests/test_reader.py`) | B1 | WP3 |
| B2 Rochat Spikevax on influenza page → flagged | | B2 | WP3 |
| B3 Zbinden (BE) — to transcribe | | B3 | WP3 |
| B4 Furrer (VS) — to transcribe | | B4 | WP3 |
| B5 Morand (VD, FR) — to transcribe | | B5 | WP3 |
| ✓ Pneumococcal ZH vs NE: different permission | `t01_pneumococcal_*` | T01 | WP2 |
| ✓ NE shingles min. age / conflict with pharmaSuisse shown | `t01_ne_shingles_64_below_min_age` | T01 | WP2 |
| ✓ GR dTpa follow-up only: first dose → not here | `t01_gr_dtp_first_dose` | T01 | WP2 |
| ✓ GR dTpa follow-up only: dose in booklet → allowed | `t01_gr_dtp_follow_up_allowed` | T01 | WP2 |
| ✓ GR dTpa follow-up only: unclear booklet entry → uncertain | `t01_gr_dtp_history_unclear` | T01 | WP2 |
| ✓ GL 2020 text → low confidence | `t01_gl_low_confidence` | T01 | WP2 |
| ✓ AI / JU pharmaSuisse only → low confidence | `t01_ai_*`, `t01_ju_*` | T01 | WP2 |
| ✓ GE pre-2027 prescription text → low confidence | `t01_ge_low_confidence` | T01 | WP2 |
| Same answer in DE and FR (template ids identical) | (holds by design: the language is not part of the request's answer) | — | WP4 |

Mock mode replays these engine answers for the three demo cases: after changing a rule,
run `python scripts/dump_demo_fixtures.py` (`tests/test_fixtures.py` fails until you do).
