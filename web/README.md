# web/ — WP4: interface, patient explainer, pitch

**Goal:** a pharmacist gets a clear answer in under 30 seconds, and the patient understands why.
React + Vite + TypeScript. Start with `npm run dev:mock` (no API needed).

```bash
npm install
npm run dev:mock    # the three demo cases on answers recorded from the real engine, no API needed (works on Windows too)
npm run dev         # real API via the /api proxy (start `uvicorn api.main:app --reload` first)
npm run build       # web/dist; `uvicorn api.main:app` then serves it at / (one process)
npm run gen:types   # src/api/openapi.ts from the API schema (venv active; no running server needed)
npm run check:i18n  # every template in DE, FR, EN and IT
npm run build && npm run lint
```

## The flow

Pharmacy setup (canton, set once) → **New consultation** (typed in) or a demo case → booklet check → questions → result → patient "Why?".

| Step | What happens |
|---|---|
| Booklet check | Entries with confidence < `MIN_READ_CONFIDENCE` (0.8, `src/lib/constants.ts`, mirrors `engine/config.py`), a reader flag, no vaccine or no date must be confirmed or rejected; the reader's `raw_text` is shown. Rejected entries are not sent. Photo upload calls `/api/read-booklet` (off in mock mode). Age, sex and (if certain and consistent with the age) the birth date go to the engine. |
| Questions | Only the facts in `next_questions`, one at a time, hard stops first (red tag). The engine decides what to ask (e.g. pregnancy only for sex f/unknown under 55; acute illness and earlier severe reactions only when a dose would be given); the UI never fills in an answer itself. When the list is empty the result shows at once and the timer stops. |
| Result | One card per vaccine, sorted red → green → amber → grey. Grey ones the patient didn't ask for are folded away. A hard stop shows once as a referral banner with its source. |
| Show calculation | The `calculation` steps, then every citation as a verbatim quote with document, page, title and version. |
| Your answers | Change any answer on the result page: one click, new answer, timer restarts (the jury's "change one fact"). |
| Patient "Why?" | Plain-language text `pt_<reason template>`, a calendar file (.ics) for the next dose. |

**Traffic light** (`src/lib/light.ts`, the only place it's decided):

| Light | When |
|---|---|
| red | `doctor_needed`, or due/booster/catch-up but the canton doesn't allow it here |
| green | `may_vaccinate_here` and `coverage: covered` |
| amber | possible here with a catch (not covered, coverage or canton unclear), `info_missing`, a next dose later, or not recommended but requested and allowed here (patient pays) |
| grey | nothing to do |

## Booklet reader output (input to the confirm screen, step 5)

`POST /read-booklet` (multipart, field `pages`, one file per photo, personal-data page first)
returns a JSON **list of `HistoryEntry`**, one per vaccination row found. Shape is
`contracts/models.py` (mirrored in `src/api/contracts.ts`):

| Field | Type | Meaning for the UI |
|---|---|---|
| `vaccine` | `"influenza" \| "covid19" \| "tbe" \| "herpes_zoster" \| "dtp" \| "pneumococcal" \| "meningococcal" \| "rsv" \| null` | `null` = not identified, or not one of the 8 case vaccines |
| `product` | string \| null | Brand / text as read (e.g. "Boostrix"). Evidence only, never recommend it |
| `date` | `YYYY-MM-DD` \| null | `null` = unreadable or only month/year known: ask the pharmacist |
| `dose_no` | int \| null | From notes like "1/2", "1re dose", "2." |
| `origin` | `"booklet" \| "stated"` | `stated` = pharmacist typed it in from what the patient said |
| `confidence` | 0–1 | Lowest field score of the row (date and vaccine). **< 0.8 and not confirmed → engine returns `info_missing`**: highlight the row |
| `confirmed` | bool | Set to `true` when the pharmacist confirms or corrects the row |
| `raw_text` | string \| null | What the reader saw, e.g. `"14.5.84 \| Td"`: show it next to the parsed values |

### Proposed extension (WP3 → WP4, not in `contracts/models.py` yet: agree first)

The local reader (`Dominik/booklet_reader/`, moving to `reader/adapters/local.py`) already
produces more per row and per patient. Useful for the confirm screen and the engine:

| Field | Type | Why |
|---|---|---|
| `page`, `row` | int | Which booklet page/row, so the UI can show the photo crop next to the values |
| `vaccine_code` | string | Exact type, e.g. `PPV23` vs `PCV13`, `dT` vs `dTpa-IPV`, `MenB` vs `MenACWY`: the pneumococcal, pertussis and meningococcal rules need it. List: `Dominik/booklet_reader/lookup/vaccine_codes.csv` |
| `date_raw`, `date_precision` | string, `day\|month\|year\|unreadable` | Show "1977 (year only)" instead of an empty date |
| `field_confidence` | `{date, vaccine, lot, …: {score, needs_review, alternatives:[{text,p}], notes[]}}` | Highlight the uncertain **field**, not the whole row; `alternatives` lets the pharmacist pick "2" or "7" with one tap |
| `flags` | list: `illegible, year_only, patient_reported, copied_entry, no_stamp, section_mismatch, dose_number_noted, unknown_product, possibly_skipped, implausible_date` | One short warning chip per flag (template ids, DE/FR) |
| `lot`, `expiry` | string \| null | Shown for checking only; `expiry` is the sticker's EXP, **not** the vaccination date |

Plus once per booklet, a `patient` block: `date_of_birth`, `age` (computed for 05.12.2026),
`sex` (`f\|m\|unknown`), `canton_hint` (from the address; only a hint, the pharmacy's
canton is what counts), each with the same `field_confidence`. `age` fills `PatientFacts.age`.

## Files

| File | What it is |
|---|---|
| `src/App.tsx` | Session state and the flow |
| `src/components/` | Header + timer, setup/start/entry, booklet + questions, result card, result page, patient screen |
| `src/api/client.ts` | The only place that calls the backend |
| `src/api/openapi.ts` | Generated from the API schema (`npm run gen:types`). Never edit by hand. |
| `src/api/contracts.ts` | Short names for the generated types only; no shape is written by hand |
| `src/api/mock.ts`, `src/api/fixtureKey.ts` | Mock mode: looks answers up in `src/api/fixtures/*.json`, recorded from the real engine by `scripts/dump_demo_fixtures.py`. Anything not recorded gets no verdict. Fixtures are bundled only in mock builds. |
| `src/demo_cases.json`, `src/demo.ts` | The three demo cases (GSK example, B2 Rochat, B5 Morand); the JSON is shared with the fixture recorder |
| `src/lib/light.ts` | Engine answer → traffic light |
| `src/i18n/{de,fr,en,it}.json` | All visible text, via `t(lang, template, params)`. No free text from any model. |
| `public/assets/` | Helix background (`scripts/make_helix_svg.py`) and the molecule mark |

## Rehearsal links (`npm run dev:mock`)

| Link | Does |
|---|---|
| `/?case=rochat` | Starts a demo case (`gsk`, `rochat`, `morand`) |
| `/?case=rochat&skip=1&lang=de` | Straight to the result: confirms all entries, answers every question "no" |
| `/?canton=NE&case=manual&age=62&want=herpes_zoster,rsv` | Entry form, pre-filled |

## Rules this folder keeps

- **Text:** all visible text comes from the i18n files. When the engine adds a template id, add it to all four (`tests/test_i18n.py` checks the engine's ids, `npm run check:i18n` that the four files agree).
- **No storage:** nothing about the patient is stored. React state only, no localStorage; even the canton is set per session (or `?canton=ZH`). "Clear session" resets it.
- **Patient text:** each reason template gets a `pt_<template>` text. If there's none, the patient button doesn't show.

## Counter assistant panel (built: `src/components/AssistantPanel.tsx`)
Design: `docs/counter-assistant.md`. Opened with "Ask the documents" above the page; "Clear session" closes and wipes it. In mock mode it answers with fixed example passages and does not scrub (the scrubber runs in Python: use `npm run dev`). A side panel where the pharmacist asks extra questions:
- The preview shows which privacy layers ran (1 patterns, 2 local model, 3 local rewrite). If a configured layer isn't running, Send is disabled (fail closed).
- "Search the documents": show passages verbatim with document, page and version.
- Ask a question: call `/api/assistant/prepare`, show **"This is what leaves the pharmacy"** (the exact outgoing text, redactions highlighted) with a Send button, then `/api/assistant/ask`.
- Rule questions come back as rule answers (link to the result card), not chatbot text.
- A visible hint: "No patient details needed; names and dates are removed before sending."
- The answer always shows its sources, numbered [P1]..[Pn] (with a model answer: exactly the passages it cites). A model summary (when the server has `ASSISTANT_LLM=openrouter`
  and the summary passed validation) sits above them, labelled "AI summary of the passages below: check the sources";
  each [Pn] jumps to its passage. If the model call failed, "Summary unavailable" shows and the passages stay the answer.
  Mock mode shows one canned summary.

## Patient sheet (print or QR), without storing anything
- Content per vaccine: status, next date, the plain-language reason (`pt_<reason id>` from i18n), the source name, and "your pharmacist decides with you". No brands. In the patient's language (DE/FR).
- **Print:** a print stylesheet (`@media print`) on the patient view; the browser's "Save as PDF" covers the PDF case.
- **QR:** the QR holds the data itself, never a link to stored data. Two options:
  1. a calendar file (`.ics` text) for the next dose, or
  2. a link to the static patient page with the answers in the URL fragment (`/patient#<compressed JSON>`). The fragment is never sent to any server, so nothing is stored; the page renders it in the browser.
- Build the QR in the browser (e.g. a small QR library); no backend call.

## Still to do

- [ ] Patient screen: side effects from the official product information (marked `TODO source`)
- [ ] QR code for the reminder (bonus); the .ics download works
- [x] Switch `contracts.ts` to the generated types
- [ ] Mock mode for Morand shows "rules not built" until `meningococcal.yaml` exists (then `make fixtures`)
