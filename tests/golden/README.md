# Golden cases

One YAML per case: `request` (an `EvaluateRequest`) and `expect` (only the
fields you list are checked; dotted paths like `canton.permission` work, a path
through a list maps over it, `{contains: x}` / `{excludes: x}` check list membership).
The whole request runs through `api.service.evaluate()`, as in the app, so
co-administration answers are checked too.
Name files `<source>_<what>.yaml`. Add a case for every rule you write.

✓ = file exists. 105 case files.

| Case | Source | Owner |
|---|---|---|
| ✓ GSK 55 healthy, ZH, shingles → not recommended | GSK deck, D01 p.15 | WP1 |
| ✓ GSK 55 immunodeficient, ZH → doctor needed | D01 p.24, D03 p.3 | WP1 |
| ✓ Facts missing → asks, never guesses | — | WP1 |
| ✓ B2 Rochat NE, Shingrix dose 2 from 15.12.2026 | B2, D01 p.15 | WP1 |
| ✓ GSK 55 healthy, ZH, influenza → due, allowed (not covered) | GSK deck, D01 p.25 | WP1 |
| ✓ B2 Rochat dT: last 07.09.2004 at 45 → booster overdue since 2024 (+ flu, COVID due) | B2, D01 | WP1 |
| ✓ dT at 65+: 10-year interval; dose before 65: 20 years | D01 p.15 | WP1 |
| B1 Meier TBE: duplicate lot VR2Q41 → confirm | B1 | WP3 |
| B1 Meier dates "3.4.15", "19/1/16" parsed | B1 | WP3 |
| ✓ B2 Rochat Spikevax on influenza page → flagged `wrong_page`, asks until confirmed (local reader output) | B2, reader output.md | WP3 |
| ✓ B2 reader output, every row confirmed → COVID due, dT booster due | B2, D01 p.15, p.16 | WP3 |
| ✓ J1 fold-out booklet (cover + 3 pages), every row confirmed → dT booster due (dTpa at 43), TBE booster due; OPV, BCG, MMR dropped | J1, D01 p.14-15, p.22 | WP3 |
| B3 Zbinden (BE) — to transcribe | B3 | WP3 |
| B4 Furrer (VS) — to transcribe | B4 | WP3 |
| B5 Morand (VD, FR) — to transcribe | B5 | WP3 |
| ✓ Pregnant → doctor needed (every vaccine); asked only for women / unknown sex under 55 | D03 p.4 | WP1 |
| ✓ No booklet, unknown status → doctor needed | D03 p.3 | WP1 |
| ✓ Severe reaction to an earlier dose → doctor needed | D01 p.43 | WP1 |
| ✓ Acute illness today → postpone (not today) | D01 p.43 | WP1 |
| ✓ Post-exposure tetanus after injury (complete / incomplete basic) | D01 p.42, D03 p.4 | WP1 |
| — Live vaccine → medical order: none of the 8 is live; Zostavax not counted instead | D01 p.15 | WP1 |
| ✓ Catch-up of basic dT/polio → medical order | D03 p.4 | WP1 |
| ✓ RSV 75+: recommended but not covered | D05 p.6, p.11 | WP1 |
| ✓ Pneumococcal by earlier dose type (PCV13/15, PCV20/21, PPV23, type missing) | D01 p.16 | WP1 |
| ✓ Pneumococcal ZH vs NE: different permission | T01 | WP2 |
| ✓ NE shingles min. age / conflict with pharmaSuisse shown | T01 | WP2 |
| ✓ GR dTpa follow-up only: first dose → not here | T01 | WP2 |
| ✓ GR dTpa follow-up only: dose in booklet → allowed | T01 | WP2 |
| ✓ GR dTpa follow-up only: unclear booklet entry → uncertain | T01 | WP2 |
| ✓ GL 2020 text → low confidence | T01 | WP2 |
| ✓ AI / JU pharmaSuisse only → low confidence | T01 | WP2 |
| ✓ GE pre-2027 prescription text → low confidence | T01 | WP2 |
| ✓ Flu + shingles same visit; unlisted pair → "unknown" (`tests/test_coadmin.py`) | D01 p.43 | WP1 |
| Same answer in DE and FR (template ids identical) | — | WP4 |
| ✓ Under 16 → doctor needed | D03 p.3 | WP1 |
| ✓ dT age at last dose unclear (24 or 25) → asks birth date | D01 p.14 | WP1 |
| ✓ COVID-19: not before 6 months after last dose; 55 no risk → not recommended | D01 p.16, p.29 | WP1 |
| ✓ Flu already given this season; flu with chronic illness → covered | D01 p.15, D02 p.7 | WP1 |
| ✓ Shingles: Zostavax in booklet does not count | D01 p.15 | WP1 |
| ✓ TBE → asks exposure; exposed → due; booster after 10 years; not exposed | D01 p.22 | WP1 |
| ✓ dT injury: clean wound → none; other wound → booster, sources conflict shown | D01 p.42, D02/D03 p.4 | WP1 |
| ✓ Birth date resolves the dT age-at-dose question | D01 p.14 | WP1 |
| ✓ Pneumococcal risk 50 covered; RSV 70 high risk not covered | D01 p.26, D05 | WP1 |
| ✓ Flu dose before mid-October → shown, not counted | D01 p.15 | WP1 |
| ✓ Pneumococcal 65+ due/covered; 50 no chronic → not recommended | D01 p.15, D02 p.10 | WP1 |
| ✓ Meningococcal 18 catch-up covered; 30 no chronic → not recommended | D01 p.14, D02 p.12 | WP1 |
| ✓ RSV 70 without chronic illness → not recommended | D05 p.6 | WP1 |
| ✓ dTpa at 25 (due; too soon after last tetanus dose) | D01 p.14, D02 p.5 | WP1 |
| ✓ Meningococcal ACWY + B: B missing, B dose 2, all done, unknown product asks | D01 p.14, D02 p.13 | WP1 |
| ✓ Timeline B2 Rochat: dT/flu/COVID/PCV now, shingles dose 2 15.12.2026, flu + COVID autumn 2027, RSV from 02.08.2034 | B2, D01 p.14-16, D05 p.6-7 | WP1 |
| ✓ Timeline GSK 55 healthy: shingles/COVID/PCV from 12.03.2036 (birth date), flu now + autumn 2027, RSV beyond 10 years | D01 p.15-16 | WP1 |
| ✓ Timeline without birth date: shingles "from age 65", never a guessed date | D01 p.15 | WP1 |
| ✓ Timeline dT: last dose at 66 → next at 76 (20.05.2032) | D01 p.15 | WP1 |
| ✓ Timeline doctor needed: no date for any vaccine | D01 p.24, D03 p.3 | WP1 |

Mock mode replays these engine answers for the three demo cases: after changing a rule,
run `python scripts/dump_demo_fixtures.py` (`tests/test_fixtures.py` fails until you do).
