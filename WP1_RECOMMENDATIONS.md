# WP1: Recommendations — what does this person need?

> **Draft proposal, written by WP4 from the data contract and the case brief.** If your work package text says something different, your text wins: change this file. **Owner:** _name_

## Goal

For each of the 8 vaccines, work out from the person's age, sex, risk answers and vaccination history whether a dose is recommended, and from when. Every result shows its calculation and cites the vaccination plan by page.

This is the medical half of the rules engine. [WP2](WP2_PHARMACY_RULES.md) adds what the pharmacy may do and who pays.

## Builds

- `recommend(person, history, answers, today)` (a pure function: no network, no storage). For each vaccine it returns:
  - `recommended`: `true` / `false`
  - `dueDate`, or `null`
  - the `calculation` steps
  - a `why` key for the pharmacist and a `patientWhy` key for the patient
  - `sources`
- Schedules for the 8 vaccines: the basic recommendation, risk groups, number of doses, intervals, boosters and catch-up limits.
- The risk questions it needs, such as `q_flu_risk` and `q_rsv_risk`, each listed with the vaccines it affects.

## Input and output

The exact shapes are in [`stella/CONTRACT.md`](stella/CONTRACT.md). WP1 fills in these fields of each `VaccineResult`: `dueDate`, `why`, `patientWhy`, `calculation`, and the `PLAN` / `RSV` entries in `sources`.

- **Text:** return keys plus parameters, never sentences, for example `{ "key": "zoster_dose2_not_yet", "params": { "date": "2026-12-15" } }`.
- **New keys:** for each new key, write a draft German text in your PR. WP4 adds the French, English and Italian versions.

**Today is 5 December 2026** for every calculation (case rule).

## Sources (read the Markdown, cite file + page)

| What | File in `GSK Data/markdown/` |
|---|---|
| Who should get what, when, how many doses | `BAG_Schweizerischer_Impfplan_2026_DE.md`: 230 KB, so grep it, don't load it whole |
| RSV: all adults ≥ 75, high risk ≥ 65, very high risk ≥ 18 | `BAG_Bulletin_2026_RSV_Impfempfehlung.md` |

- **Page numbers:** cite the page from the `<!-- page N -->` marker above the passage.
- **When the Markdown fails:** open the PDF only for figures or garbled tables. The RSV algorithm figure is missing from the Markdown.
- **Conflicts:** if your code and the document disagree, the document is right.

## Rules

- **No medical advice.** The output supports the pharmacist, who decides.
- **Uncertain booklet entries:** use only entries with `confirmed: true`. Treat `uncertain` or `illegible` entries as unknown, never as given.
- **Brands:** treat no brand or product as better than another.

## Test cases

The interface's mock engine has the expected answers worked out by hand. Your engine should reproduce them. Each case is described in [`stella/DEMO_SCRIPT.md`](stella/DEMO_SCRIPT.md).

| Case | Expected (WP1 part) |
|---|---|
| GSK example: 55, ZH, no booklet, no risk | Flu: allowed, not recommended. Shingles: not recommended (from 65, or from 50 with immunodeficiency) |
| B2 Rochat: 67, NE | Pneumococcal recommended once ≥ 65. dT booster due since 07.09.2024. Flu and COVID due this season. Shingles dose 2 from 15.12.2026 |
| B5 Morand: 19, VD | MenB dose 2 due since 12.10.2026. Catch-up only until her 20th birthday |

Also run booklets B1, B3 and B4 by hand and write down the expected answers with page citations. These become the team's accuracy figure for the pitch.

## Done when

- All 8 vaccines are covered.
- The three demo cases above give the expected results.
- Every result has a calculation and at least one `PLAN` or `RSV` source with a page.
- B1, B3 and B4 are checked by hand against the vaccination plan.

## Hand-off

Export `recommend()` from a JavaScript module, ideally in `stella/navigator-ui/src/engine/`, the folder the interface already loads from. WP2 calls it from `evaluate()`.

## Open questions

- Does the engine run in the browser (JavaScript) or behind a small local API? The interface assumes the browser, which keeps "nothing leaves the device" simple.
- Do WP1 and WP2 share one module or two? The contract works either way.
