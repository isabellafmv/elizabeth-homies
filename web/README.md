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
npm test            # unit tests (tests/*.test.ts, Node's own runner): the calendar/QR builder
npm run build && npm run lint
```

## The flow

Pharmacy setup (canton, set once) → **New consultation** (typed in) or a demo case → booklet check → questions → result → patient "Why?" / patient sheet.

| Step | What happens |
|---|---|
| Booklet check | Entries with confidence < `MIN_READ_CONFIDENCE` (0.8, `src/lib/constants.ts`, mirrors `engine/config.py`), a reader flag, no vaccine or no date must be confirmed or rejected; the reader's `raw_text` is shown. Rejected entries are not sent. Photo upload calls `/api/read-booklet` (off in mock mode). Age, sex and (if certain and consistent with the age) the birth date go to the engine. |
| Questions | Only the facts in `next_questions`, one at a time, hard stops first (red tag). The engine decides what to ask (e.g. pregnancy only for sex f/unknown under 55; acute illness and earlier severe reactions only when a dose would be given); the UI never fills in an answer itself. When the list is empty the result shows at once and the timer stops. |
| Result | One summary sentence ("Today possible here: … Later: … from …. Doctor needed: …"), then the co-administration line when ≥ 2 vaccines are given today (source behind a tap), then the cards grouped under Vaccinate today / Later / Doctor needed / Clarify first / Nothing to do (`lib/light.ts: groupOf`, `lib/summary.ts`). Grey ones the patient didn't ask for are folded. Each card has three chips, icon + words: Due? · Allowed here? (with the low-confidence hint) · Covered? (`coverage_note`). An open fact is asked right in the card. A hard stop shows once as a referral banner with its source. |
| Show calculation | The `calculation` steps, then every citation as a verbatim quote with document, page, title and version. |
| Your answers | Change any answer on the result page: one click, new answer, timer restarts (the jury's "change one fact"). |
| Patient "Why?" | Plain-language text `pt_<reason template>`, the patient info sections (below), a calendar file (.ics) and a calendar QR for the next dose. |
| Patient sheet | "Patient sheet" on the result page: see the section below. |

**Traffic light** (`src/lib/light.ts`, the only place it's decided):

| Light | When |
|---|---|
| red | `doctor_needed`, or due/booster/catch-up but the canton doesn't allow it here |
| green | `may_vaccinate_here` and `coverage: covered` |
| amber | possible here with a catch (not covered, coverage or canton unclear), `info_missing`, a next dose later, or not recommended but requested and allowed here (patient pays) |
| grey | nothing to do |

**Groups** (`groupOf`, from the light): red → Doctor needed; `info_missing` or open facts → Clarify first; due and possible here → Vaccinate today; postponed today or a later next date → Later; the rest → Nothing to do.

## Booklet reader output (input to the confirm screen, step 5)

`POST /read-booklet` (multipart, field `pages`, one file per photo or a PDF scan, personal-data
spread first) returns `BookletRead` = `{person, entries}` (`contracts/models.py`, generated into
`src/api/openapi.ts`; example `contracts/examples/booklet_read.json`). Which reader answers is
`READER` on the API (`reader/README.md`): `mock`, `samples` (Dominik's recorded reads) or `local`
(live vision model, about 20–60 s per photo). A failed read is HTTP 502: the UI shows
`booklet_read_error` and the pharmacist enters by hand.

**`entries[]`: `HistoryEntry`**, one per vaccination row of one of the eight vaccines:

| Field | Type | Meaning for the UI |
|---|---|---|
| `vaccine` | `"influenza" \| "covid19" \| "tbe" \| "herpes_zoster" \| "dtp" \| "pneumococcal" \| "meningococcal" \| "rsv" \| null` | `null` = not identified |
| `product` | string \| null | Brand as read (e.g. "Boostrix"). Evidence only, never recommend it |
| `date` | `YYYY-MM-DD` \| null | `null` = unreadable or only month/year known |
| `dose_no` | int \| null | From notes like "1/2", "1re dose", "2." |
| `origin` | `"booklet" \| "stated"` | `stated` = pharmacist typed it in from what the patient said |
| `confidence` | 0–1 | Lowest of the date and vaccine scores |
| `confirmed` | bool | Set to `true` when the pharmacist confirms the row |
| `raw_text` | string \| null | What the reader saw, `"<date> \| <vaccine>"`: shown next to the parsed values |
| `vaccine_code` | string \| null | Exact type (`dT`, `dTpa`, `PCV13`, `PPV23` …) where a rule needs it |
| `flags` | list | Why the row waits for the pharmacist; one chip each (`booklet_flag_<flag>`): `illegible, possibly_skipped, implausible_date, unknown_product, wrong_page, patient_reported, copied_entry, year_only, needs_review` |

A row needs a decision (`demo.ts: needsConfirmation`, same rule as `engine/facts.py: usable`) when
`vaccine` or `date` is null, `confidence < 0.8`, or it has any flag.

**`person`: `BookletPerson` \| null** — `birth_date`, `sex` (`f`/`m`/null), `confidence`, `raw_text`,
`flags`. Pre-fills age and sex only when certain (no flags, confidence ≥ 0.8) and only empty fields
(`lib/person.ts`). Never name or address.

Still open (WP3 → WP4): per-field confidence and one-tap `alternatives` ("2" or "7"), the photo crop
next to each row (`page`, `row`, `photo`). The reader has them; the contract does not carry them yet.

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
| `src/components/PatientSheet.tsx`, `src/components/QrCode.tsx` | Patient sheet (print / PDF) and the QR (SVG from `uqr`) |
| `src/lib/ics.ts`, `src/lib/reminder.ts` | Calendar event for the next dose: .ics file and QR text; tests in `tests/ics.test.ts` |
| `src/components/PlanTimeline.tsx`, `src/lib/plan.ts` | "Your next vaccinations" (`EvaluateResponse.plan`): when in words per locale, calendar entries, QR per dated item, "Add all to calendar"; tests in `tests/plan.test.ts` |
| `src/i18n/{de,fr,en,it}.json` | All visible text, via `t(lang, template, params)`. No free text from any model. |
| `public/assets/` | Helix background (`scripts/make_helix_svg.py`) and the molecule mark |

## Rehearsal links (`npm run dev:mock`)

| Link | Does |
|---|---|
| `/?case=rochat` | Starts a demo case (`gsk`, `gsk65`, `rochat`, `morand`) |
| `/?case=gsk65&skip=1&lang=en` | GSK example at 65: flu + shingles both due and covered, "can be given together today" line |
| `/?case=rochat&skip=1&lang=de` | Straight to the result: confirms all entries, answers every question "no" |
| `/?canton=NE&case=manual&age=62&want=herpes_zoster,rsv` | Entry form, pre-filled |
| `/?case=gsk&skip=1&sheet=1` | GSK example: straight to the patient sheet (DE) |
| `/?case=rochat&skip=1&sheet=1&branch=Pharmacie%20du%20Lac` | Rochat: patient sheet (FR) with the pharmacy name; shingles dose 2 on 15.12.2026 has a QR |
| `/?case=morand&skip=1&sheet=1` | Morand: patient sheet (FR); meningococcal at the doctor's (not on the VD list) |
| `/?case=rochat&skip=1&sheet=1&sheetlangs=de` | Rochat timeline (DE): dT/flu/COVID/pneumococcal now, shingles dose 2 15.12.2026, flu + COVID autumn 2027, RSV from 02.08.2034; 4 QRs |
| `/?case=gsk&skip=1&sheet=1` | GSK 55: flu now + from 15 Oct 2027, shingles "from age 65" (no birth date in the demo) |
| `/?case=rochat&skip=1&lang=de` | Result page: the compact timeline under the cards, for the pharmacist to explain |

`&sheet=1` opens the patient sheet once the result is there; `&branch=` sets the pharmacy name printed on it (also on the setup screen; per session, never stored).

## Rules this folder keeps

- **Text:** all visible text comes from the i18n files. When the engine adds a template id, add it to all four (`tests/test_i18n.py` checks the engine's ids, `npm run check:i18n` that the four files agree).
- **No storage:** nothing about the patient is stored. React state only, no localStorage. The
  pharmacy (canton, name) is set once at installation: `PHARMACY_CANTON=NE PHARMACY_NAME="Apotheke
  am See" uvicorn api.main:app` (mock mode: `VITE_PHARMACY_CANTON`, `VITE_PHARMACY_NAME`); `/api/health`
  passes it to the UI. Without it the UI asks for the canton; `?canton=ZH` in the link wins. The canton
  and pharmacy buttons in the header change both until reload. "Clear session" clears the patient only.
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
Built: `src/components/PatientSheet.tsx`. Everything is made in the browser; nothing is stored or sent.
- **Content:** summary sentence, co-administration line, vaccines grouped like the result page, each with a coverage line (`pt_<coverage_note>`). Header with pharmacy name + canton (the pharmacy's) and consultation date. Per vaccine the patient asked about or that is due (now or later): vaccine name (never a brand), status (`pt_status_*`), next date, the plain-language reason `pt_<reason template>` (vaccines without one are left out), the source as "title, page" (the first citation; the full list stays on the result card), and "Your pharmacist decides with you". If the canton doesn't allow it here: "given by your doctor" (`pt_where_doctor`). No patient name, birth date or booklet data.
- **Language:** starts in the UI language; the sheet has its own DE/FR/EN/IT switch (the pharmacist's screen stays as it is).
- **Print / PDF:** "Print / save as PDF" calls `window.print()`; `@media print` in `src/index.css`: A4, black on white, no app chrome, a vaccine never split across two pages. No PDF library.
- **QR per next dose:** holds the calendar event itself (VCALENDAR/VEVENT, date-only, title like "Shingles vaccine, dose 2", "Bring your vaccination booklet", reminder at 09:00 the day before), never a link. `uqr` (MIT, no dependencies, ~3.7 kB gzipped) draws it as SVG. The QR copy always has DTEND (without it Android shows the event lasting until 01.01.1970). Budget: 412 bytes = QR version 15, error correction M, printed at 5 cm (~0.59 mm a module); the description is dropped if a title would not fit (`tests/ics.test.ts` checks all 8 vaccines × 4 languages: 343–383 bytes, description kept). The dose number comes from the engine's `calc_last_dose` step; without it the title has no number. The .ics download stays.
- **Your next vaccinations** (`PlanTimeline`, from `EvaluateResponse.plan`, engine/plan.py): under the groups, one row
  per item: when ("Now", "from 15.12.2026", "15 October – 31 December 2027", "from age 65"), vaccine, one sentence
  (`pt_plan_<kind>`, plus the RSV timing note), source (title, page). "Ask your doctor about: …" for `doctor_needed`
  vaccines (no date). Footer: `plan_footer` ("Recommendations can change …"). Dated items (not "now", not "from age")
  get a QR (5 cm, the tested size) and a .ics: a dose as an all-day event with a reminder the day before, a season as
  a reminder at 09:00 on its first day (`ALARM_SAME_DAY`). "Add all to calendar" = one .ics with every dated item.
  A vaccine whose date is in the timeline has its QR there only (not twice). Print: the section is never split; if it
  doesn't fit after the groups it starts on a new page. The same timeline, compact (no QR), is on the result page.
- **Phone scan (5 Dec 2026):** iPhone 14 Pro camera: scans, and the calendar entry is correct. Android: the first version (without DTEND) showed 15.12 until 01.01.1970; fixed by always sending DTEND; rescanned on Android: correct. The QR text also decodes byte-exact with an independent decoder (jsQR).

- **Patient info** (`src/components/PatientInfo.tsx`): per vaccine three short sections, *Protects against* (`pt_<v>_benefit`), *What to expect* (`pt_<v>_side_effects` + `pt_general_safety` + "ask your pharmacist") and *Cost* on every vaccine (`lib/patientInfo.ts: costSection`): the patient's coverage today with its D02/D03 source; else, when the engine says a vaccine is recommended only from an age (`due_from_age` in the rule), what OKP pays then; else the general KLV Art. 12a rule (D02 p.2). Covered adds "no deductible, usual co-payment" (D02 p.2). The sheet shows one "when" line: the status ("Jetzt fällig"), the next dose date, or "Fällig ab 65 Jahren" / the date with a birth date, instead of "Heute nicht fällig". Each has its source (title, page, version) under it; a section without a source is not shown. Same text on the sheet, the "Why?" view and the pharmacist's "Patient info" link on each card. Print: compact sizes, a vaccine never splits.

## Still to do

- [x] Patient info: protects against / what to expect / cost, sourced (`engine/rules/_patient_info.yaml`)
- [x] QR code for the reminder (calendar event in the QR, patient sheet)
- [x] Scan the QR with an iPhone camera (iPhone 14 Pro)
- [x] Scan the QR with an Android camera (after the DTEND fix)
- [x] Switch `contracts.ts` to the generated types
- [ ] Mock mode for Morand shows "rules not built" until `meningococcal.yaml` exists (then `make fixtures`)
