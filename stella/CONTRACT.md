# Data contract: rules engine ↔ interface (proposal)

**Status:** draft for the team to agree on. **Owner:** Stella (WP4). Please comment or change it in a PR.

This file defines the data the interface sends to the rules engine and what it gets back. It also defines the data the booklet reader hands over. If we all build against this contract, everyone can work in parallel. The interface already runs on mock data in this format (see [`navigator-ui/`](navigator-ui/)). When the real engine is ready, we swap one import.

## Three rules behind the design

1. **The engine returns keys, not sentences.** Every explanation is a `{ key, params }` pair, and the interface turns it into German, French, English or Italian from fixed templates. This makes every language give **identical** results, which the jury tests, and keeps the AI model out of the final wording.
2. **Every result carries its sources.** Each result has `sources` with document + page, as the case rules require.
3. **The engine tells the interface which questions are still open.** The interface asks only the questions that can still change an answer, hard stops first.

## The call

```js
evaluate(request) → response   // pure function, no network, no storage
```

The interface calls `evaluate` again after every answer or booklet confirmation, until `questions` is empty.

## Request (interface → engine)

```jsonc
{
  "today": "2026-12-05",                 // case rule: 5 Dec 2026
  "canton": "NE",                        // from the pharmacy setup screen
  "person": { "birthDate": "1959-08-02", "sex": "m" },   // or { "age": 67 } when typed at the counter; sex "f" | "m" | null
  "requested": ["herpes_zoster"],        // what the patient asked for; empty = check all 8
  "booklet": true,                       // false = no booklet; the engine may then ask q_status_unknown
  "answers": { "q_immuno": false },      // question id → true/false
  "history": [ /* HistoryEntry[], from the booklet reader, after confirmation */ ]
}
```

### HistoryEntry (booklet reader → interface → engine)

```jsonc
{
  "id": "b2-dt-1977",
  "vaccine": "dtp",                      // one of the vaccine ids below, or "other"
  "product": "rappel Tétanos",           // as written or printed in the booklet
  "date": "1977-01-01",
  "datePrecision": "year",               // "day" | "month" | "year"
  "confidence": "uncertain",             // "certain" | "uncertain" | "illegible"
  "note": { "key": "entry_copied", "params": {} },   // why it is uncertain
  "confirmed": null,                     // null = not yet checked, true/false = pharmacist's decision
  "booklet": { "id": "B2", "page": 2 }
}
```

The booklet reader **must not guess**. Anything it can't read with certainty is `uncertain` or `illegible`, and the interface makes the pharmacist confirm or reject it before showing results.

## Response (engine → interface)

```jsonc
{
  "questions": [                         // still open, in the order to ask; hard stops first
    { "id": "q_immuno", "key": "q_immuno", "hardStop": true, "affects": ["*"] }
  ],
  "referral": null,                      // or { "why": {key, params}, "sources": [...] } if a hard stop applies to the whole visit
  "results": [ /* VaccineResult[] */ ]
}
```

### VaccineResult

```jsonc
{
  "vaccine": "herpes_zoster",
  "status": "amber",                     // see traffic light below
  "action": "give_from",                 // "give_today" | "give_from" | "self_pay_possible" | "refer_doctor" | "none"
  "dueDate": "2026-12-15",               // or null
  "pharmacy": "allowed",                 // "allowed" | "follow_up_only" | "not_in_list"  (02_Cantonal_table.xlsx)
  "doctorNeeded": false,
  "coverage": "covered",                 // "covered" | "not_covered" | "covered_with_doctor_order" | "unknown"
  "why":        { "key": "zoster_dose2_not_yet", "params": { "date": "2026-12-15" } },  // one line for the pharmacist
  "patientWhy": { "key": "pt_zoster_65", "params": {} },                               // plain language for the patient
  "calculation": [                       // the "Show calculation" steps
    { "key": "calc_last_dose", "params": { "dose": 1, "date": "2026-10-15" } },
    { "key": "calc_interval_months", "params": { "months": 2 } },
    { "key": "calc_due_from", "params": { "date": "2026-12-15" } }
  ],
  "sources": [
    { "doc": "PLAN", "page": 15 },
    { "doc": "KLV", "page": 19, "ref": "§4.17" },
    { "doc": "CANTON", "ref": "Rules: NE|Herpes zoster (shingles)" }
  ]
}
```

### Traffic light

| Status | Meaning at the counter |
|---|---|
| `green` | Can be given here today, and basic insurance (OKP) pays. |
| `amber` | Possible here, but with a catch: not due yet, the patient pays, or an entry still needs confirming. |
| `red` | Not in this pharmacy: refer to a doctor (canton doesn't allow it, or a medical order is needed). |
| `grey` | Nothing to do: up to date or not recommended. |

## Shared ids

**Vaccines** (the 8 in scope): `influenza`, `covid19`, `tbe`, `herpes_zoster`, `dtp` (diphtheria-tetanus-pertussis ± polio), `pneumococcal`, `meningococcal`, `rsv`.

**Source documents** (`doc`), which map to the files in `GSK Data/`:

| id | File |
|---|---|
| `PLAN` | `BAG_Schweizerischer_Impfplan_2026_DE` |
| `KLV` | `BAG_KLV_Art12a_Referenzdokument_Impfungen_2027-01-01` |
| `KLV_COMMENT` | `BAG_Kommentar_KLV_Aenderungen_2026-07-01_2027-01-01` |
| `RSV` | `BAG_Bulletin_2026_RSV_Impfempfehlung` |
| `CANTON` | `02_Cantonal_table.xlsx` (`ref` = sheet + key, e.g. `Rules: ZH\|Influenza`) |

Page numbers are the PDF pages, the same as the `<!-- page N -->` markers in the Markdown.

**Text keys:** every `key` the engine returns needs a template in all four languages: German and French in [`navigator-ui/src/i18n.js`](navigator-ui/src/i18n.js), English and Italian in [`navigator-ui/src/lang/`](navigator-ui/src/lang/). If the engine adds a key, add all four in the same PR (a draft German text is enough to start; `test.html` lists what's missing). The interface shows any missing template in red so it can't slip through.

## Canton table as code

`navigator-ui/src/engine/canton-rules.js` holds the `Rules` sheet of `02_Cantonal_table.xlsx` as `CANTON_RULES[canton][vaccine] = { permission, minAge, ref, sourceDate }`. It's generated by `python stella/scripts/export_cantonal_rules.py`. The rules engine is welcome to import it instead of reading the Excel itself. Re-run the script if the Excel changes; don't edit the output by hand.

## Open questions for the team

- Does the engine run in the browser (JavaScript) or behind a small local API? The contract works for both. Running in the browser keeps "nothing leaves the device" simple.
- Who owns the text templates: the engine side (they know the rules) or WP4 (wording)? My proposal: the engine adds keys with a draft German text, and WP4 writes the final DE/FR wording.
