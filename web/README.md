# web/ — WP4: interface, patient explainer, pitch

**Goal:** a pharmacist gets a clear answer in under 30 seconds, and the patient understands why.
React + Vite + TypeScript. Start with `npm run dev:mock` (no API needed).

## To build (in this order)
1. Pharmacy setup screen (canton, set once).
2. Counter flow: ask only questions in `next_questions`, hard stops first.
3. Result card per vaccine (exists in `src/components/ResultCard.tsx`): traffic light, allowed here or doctor needed, covered or not, one-line why.
4. Show calculation + source panel (quote, document, page, version).
5. Booklet upload + confirm screen (`readBooklet()` in `src/api/client.ts`; low-confidence rows highlighted with `raw_text`).
6. Patient "Why?" screen and patient sheet (see below), "clear session", visible answer timer.

## Patient sheet (print or QR), without storing anything
- Content per vaccine: status, next date, the plain-language reason (`pt_<reason id>` from i18n), the source name, and "your pharmacist decides with you". No brands. In the patient's language (DE/FR).
- **Print:** a print stylesheet (`@media print`) on the patient view; the browser's "Save as PDF" covers the PDF case.
- **QR:** the QR holds the data itself, never a link to stored data. Two options:
  1. a calendar file (`.ics` text) for the next dose, or
  2. a link to the static patient page with the answers in the URL fragment (`/patient#<compressed JSON>`). The fragment is never sent to any server, so nothing is stored; the page renders it in the browser.
- Build the QR in the browser (e.g. a small QR library); no backend call.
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
