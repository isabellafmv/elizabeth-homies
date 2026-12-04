# Golden cases

One YAML per case: `request` (an `EvaluateRequest`) and `expect` (only the
fields you list are checked; dotted paths like `canton.permission` work).
Name files `<source>_<what>.yaml`. Add a case for every rule you write.

Target: 20 to 30 cases by H2. ✓ = file exists.

| Case | Source | Owner |
|---|---|---|
| ✓ GSK 55 healthy, ZH, shingles → not recommended | GSK deck, D01 p.15 | WP1 |
| ✓ GSK 55 immunodeficient, ZH → doctor needed | D01 p.24, D03 p.3 | WP1 |
| ✓ Facts missing → asks, never guesses | — | WP1 |
| ✓ B2 Rochat NE, Shingrix dose 2 from 15.12.2026 | B2, D01 p.15 | WP1 |
| GSK 55 healthy, ZH, influenza → due, allowed | GSK deck, D01 | WP1 |
| B2 Rochat dT: last 07.09.2004 at 45 → booster overdue since 2024 | B2, D01 | WP1 |
| dT at 65+: 10-year interval | D01 | WP1 |
| B1 Meier TBE: duplicate lot VR2Q41 → confirm | B1 | WP3 |
| B1 Meier dates "3.4.15", "19/1/16" parsed | B1 | WP3 |
| B2 Rochat Spikevax on influenza page → flagged | B2 | WP3 |
| B3 Zbinden (BE) — to transcribe | B3 | WP3 |
| B4 Furrer (VS) — to transcribe | B4 | WP3 |
| B5 Morand (VD, FR) — to transcribe | B5 | WP3 |
| Pregnant → doctor needed (every vaccine) | D03 p.4 | WP1 |
| No booklet, unknown status → doctor needed | D03 p.3 | WP1 |
| Post-exposure tetanus after injury | National_2027 | WP1 |
| Live vaccine → medical order | National_2027 | WP1 |
| Catch-up of basic dT/polio → medical order | National_2027 | WP1 |
| RSV 75+: recommended but not covered | D05 | WP1 |
| ✓ Pneumococcal ZH vs NE: different permission | T01 | WP2 |
| ✓ NE shingles min. age / conflict with pharmaSuisse shown | T01 | WP2 |
| ✓ GR dTpa follow-up only: first dose → not here | T01 | WP2 |
| ✓ GR dTpa follow-up only: dose in booklet → allowed | T01 | WP2 |
| ✓ GR dTpa follow-up only: unclear booklet entry → uncertain | T01 | WP2 |
| ✓ GL 2020 text → low confidence | T01 | WP2 |
| ✓ AI / JU pharmaSuisse only → low confidence | T01 | WP2 |
| ✓ GE pre-2027 prescription text → low confidence | T01 | WP2 |
| Flu + shingles same visit → co-administration answer | D01 | WP1 |
| Same answer in DE and FR (template ids identical) | — | WP4 |
