# web/ — WP4: interface, patient explainer, pitch

**Goal:** a pharmacist gets a clear answer in under 30 seconds, and the patient understands why.
React + Vite + TypeScript. Start with `npm run dev:mock` (no API needed).

## To build (in this order)
1. Pharmacy setup screen (canton, set once).
2. Counter flow: ask only questions in `next_questions`, hard stops first.
3. Result card per vaccine (exists in `src/components/ResultCard.tsx`): traffic light, allowed here or doctor needed, covered or not, one-line why.
4. Show calculation + source panel (quote, document, page, version).
5. Booklet upload + confirm screen (`readBooklet()` in `src/api/client.ts`; low-confidence rows highlighted with `raw_text`).
6. Patient "Why?" screen in plain DE/FR, QR calendar reminder for the next dose (built in the browser), "clear session", visible answer timer.
7. Pitch deck + demo script: GSK example, B2 Rochat in French, a doctor-needed case.

```bash
npm install
npm run dev:mock   # UI on contracts/examples/evaluate_response.json, no API needed
npm run dev        # real API via the /api proxy (start `make api` first)
npm run gen:types  # src/api/openapi.ts from the running API
npm run build && npm run lint
```

- `src/api/client.ts` is the only place that calls the backend.
- `src/api/contracts.ts` mirrors `contracts/models.py` by hand; switch to the generated `openapi.ts` once the shapes settle.
- All visible text comes from `src/i18n/{de,fr}.json` via `t(lang, template, params)`. No free text from any model. `tests/test_i18n.py` checks both files have the same keys.
- Nothing about the patient is stored: React state only, no localStorage. "Clear session" resets it.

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
| `flags` | list: `illegible, year_only, patient_reported, copied_entry, no_stamp, section_mismatch, dose_number_noted, unknown_product` | One short warning chip per flag (template ids, DE/FR) |
| `lot`, `expiry` | string \| null | Shown for checking only; `expiry` is the sticker's EXP, **not** the vaccination date |

Plus once per booklet, a `patient` block: `date_of_birth`, `age` (computed for 05.12.2026),
`sex` (`f\|m\|unknown`), `canton_hint` (from the address; only a hint, the pharmacy's
canton is what counts), each with the same `field_confidence`. `age` fills `PatientFacts.age`.
