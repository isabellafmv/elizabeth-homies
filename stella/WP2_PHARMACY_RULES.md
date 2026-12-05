# WP2: Pharmacy rules — what may this pharmacy do, who pays, when to refer?

> **Draft proposal, written by WP4 from the data contract and the case brief.** If your work package text says something different, your text wins: change this file. **Owner:** _name_

## Goal

Combine [WP1](WP1_RECOMMENDATIONS.md)'s recommendations with three sets of rules: the canton's permissions, the insurance rules that apply from 1 January 2027, and the national hard stops. The result is one traffic light per vaccine, and a doctor referral wherever the documents require one.

WP2 owns the final `evaluate(request) → response` that the interface calls.

## Builds

- `evaluate(request)`, exactly as in [`stella/CONTRACT.md`](stella/CONTRACT.md). It calls WP1's `recommend()` and adds, for each vaccine:
  - `pharmacy`: `allowed` / `follow_up_only` / `not_in_list`, from the canton table
  - `coverage`: `covered` / `not_covered` / `covered_with_doctor_order` / `unknown`, from KLV Art. 12a
  - `doctorNeeded`, `status` (green / amber / red / grey) and `action`
  - the `KLV` / `KLV_COMMENT` / `CANTON` entries in `sources`
- **Hard stops**, asked first. The national ones are: under 16, pregnancy, immunodeficiency, unknown vaccination status, live vaccines and post-exposure cases. If one applies to the whole visit, set `referral`.
- **The `questions` list:** only the questions that can still change an answer, hard stops first. Return an empty list once nothing can change the result. The interface then goes straight to the result.

## Already done for you

- **Canton table:** [`stella/navigator-ui/src/engine/canton-rules.js`](stella/navigator-ui/src/engine/canton-rules.js) holds the canton table as code: `CANTON_RULES[canton][vaccine] = { permission, minAge, ref, sourceDate }`. It's generated from the Excel by `python stella/scripts/export_cantonal_rules.py`, so don't edit it by hand.
- **Partial mock:** the mock engine already handles canton permission, minimum age and the national hard stops for typed-in cases ([`mock-engine.js`](stella/navigator-ui/src/engine/mock-engine.js), `evaluateManual`). Start from it.

## Traffic light

| Status | When |
|---|---|
| `green` | Recommended, due now, allowed in this canton, covered by basic insurance |
| `amber` | Possible here, but with a catch: not due yet, the patient pays, or an entry still needs confirming |
| `red` | Doctor needed: the canton doesn't allow it, a medical order is required, or a hard stop applies |
| `grey` | Nothing to do: up to date, or not recommended |

## Sources (read the Markdown, cite file + page)

| What | Where |
|---|---|
| May a pharmacy in canton X give vaccine Y, and from what age? | `GSK Data/02_Cantonal_table.xlsx` (primary, frozen 2.12.2026), already in `canton-rules.js` |
| Cross-check for the canton table | `GSK Data/markdown/pharmaSuisse_Erlaubte_Impfungen_Apotheke_Kantone_2026-11-11.md` |
| Does basic insurance pay, for which indication and schedule? | `GSK Data/markdown/BAG_KLV_Art12a_Referenzdokument_Impfungen_2027-01-01.md` |
| When is a medical order needed? | `GSK Data/markdown/BAG_Kommentar_KLV_Aenderungen_2026-07-01_2027-01-01.md`, §2.1 (p. 4) |

- **Page numbers:** cite the page from the `<!-- page N -->` marker.
- **Canton citations:** cite canton rules as `{ "doc": "CANTON", "ref": "Rules: NE|Herpes zoster (shingles)" }`.
- **Conflicts:** if your code and a document disagree, the document is right.

## Rules

- **Explicit rules:** canton and insurance rules are explicit code, not a language model's judgement (case brief).
- **When in doubt, refer.** If the documents don't clearly allow it, the result is red with the reason, not green.
- **Text:** keys plus parameters, never sentences. Write a draft German text for each new key; WP4 adds FR / EN / IT.

## Test cases

The expected results are in [`stella/DEMO_SCRIPT.md`](stella/DEMO_SCRIPT.md), including the "change one fact" table the jury will try.

| Case | Expected (WP2 part) |
|---|---|
| GSK example: 55, ZH | Flu and shingles allowed in ZH pharmacies, neither covered at 55 without a risk factor → amber |
| B2 Rochat: 67, NE | Pneumococcal not on NE's list → red. dT, flu, COVID allowed and covered → green |
| B5 Morand: 19, VD | MenB due and covered, but not allowed in VD pharmacies → red |
| Morand + "pregnant: yes" | `referral` for the whole visit (KLV commentary §2.1) |
| Rochat + reject the 1977 dT entry | dT turns red: fewer than 3 documented doses, so catch-up needs a medical order |

## Done when

- `evaluate()` passes [`stella/navigator-ui/test.html`](stella/navigator-ui/test.html) when it is swapped in for the mock: contract fields, sources and templates.
- The cases above give the expected results.
- All 26 cantons × 8 vaccines give a result, with no gaps.

## Hand-off

In `stella/navigator-ui/src/app.js`, change the import from `./engine/mock-engine.js` to your module and set `USING_MOCK = false`. WP4 will help with this.
