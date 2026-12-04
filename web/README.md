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
