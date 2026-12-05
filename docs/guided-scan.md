# Guided scan: proposal for the booklet upload step

**Status:** proposal for WP4 (`web/`), refining step 5 of [`web/README.md`](../web/README.md) ("Booklet upload + confirm screen"). It uses only existing contracts (`contracts/models.py`: `HistoryEntry`, `PatientFacts`, `PharmacyProfile`). The one part that would need a new endpoint is marked **v2** and needs team agreement first (see `contracts/README.md`).

## What the 13 booklet photos show

- **Every photo is a double-page spread**, so one capture is two pages.
- **The first spread is always "personal details + Diphtherie/Tetanus/Pertussis/Polio"**, in all 5 booklets, German (B1, B3, B4) and French (B2, B5).
- **The remaining spreads vary in order and number.** There are 2–3 spreads in total, combining the sections MMR, FSME/TBE, influenza and "Andere Impfungen / Autres vaccinations". For example, page 3 is MMR in B1 but FSME in B4. So a fixed order for the remaining pages would not work.
- **Every page has a large printed heading** naming its section.
- **Pneumococcal, zoster, RSV, COVID and meningococcal have no page of their own.** They appear only on the "other vaccinations" page, mixed with travel and hepatitis vaccines. Those rows come back as `HistoryEntry.vaccine = null` if they're not one of the 8.

So: **fixed first spread, free order after that.** This matches `POST /read-booklet`, which already expects the personal-data page first.

## Flow (v1: no contract changes)

1. **First spread (fixed).**
   - Prompt: "Photo of the first double page (name and birth date)."
   - Show an overlay frame for a double page.
2. **Remaining spreads (any order).**
   - Prompt: "Now the other double pages, in any order."
   - After each photo, show a thumbnail with two section chips that the **pharmacist taps** (DTP-Polio · MMR · FSME · Influenza · Other). That's about one second per spread, and no backend is needed.
   - Each thumbnail can be retaken or deleted.
3. **Live checklist** built from the chips, always visible, e.g.
   `✓ Personal + DTP-Polio  ✓ FSME  ✓ Influenza  ✓ Other  – MMR not scanned`
4. **"All pages scanned?"**
   - If the answer is **No / not sure**, the unscanned sections stay visibly missing on the confirm screen and the result cards.
   - How this maps to `PatientFacts` is an open point for WP1: `has_record` only means "booklet present", not "booklet complete". Until that's settled, the UI just shows the gap.
5. **Read.** `readBooklet(pages)` with the first spread first, then the rest. It returns `HistoryEntry[]`.
6. **Confirm screen** (already planned in `web/README.md`).
   - Highlight rows with low `confidence` and show their `raw_text`. The pharmacist can **confirm** (`confirmed: true`), **edit**, or leave them unreadable.
   - Leave unreadable values `null`, and never pre-fill a guess (CLAUDE.md rule 3).
7. **Counter questions.** Ask **only** what the engine returns in `next_questions`, as `web/README.md` step 2 says. Don't hard-code a questionnaire here.

## Camera on a laptop (implemented)

Desktop browsers ignore `<input capture>`, so step 1 also offers **"Take photos with camera"**
(`web/src/components/CameraCapture.tsx`, helpers in `web/src/lib/capture.ts`):

- A live `getUserMedia` preview with a double-page frame. The rear camera is used if there is one, otherwise the webcam. A camera picker appears when there are several cameras.
- The prompt asks for the personal-data spread first, then the others in any order. Each photo can be retaken or deleted, and the first is badged "personal details".
- **Done** passes the JPEGs (in memory, named in upload order) to the same `onScan(files)` → `readBooklet()` path as a file upload. Nothing is stored; the camera stops when the dialog closes.
- It needs https or localhost. When the camera is denied, missing, busy or not supported, a message says so and the file/PDF button still works.
- Section chips (steps 2–3 above) are not built yet.

## Rules this flow must keep (from CLAUDE.md)

- **Canton:** comes from `PharmacyProfile.canton`, set once at pharmacy setup. Never take it from the patient's address in the booklet.
- **Personal page:** read only what the rules need, i.e. the birth date for `age`. Don't show or keep name or address beyond the confirm screen.
- **Nothing stored:** images and results live in React state only, with no localStorage. "Clear session" wipes everything.
- **No free text:** every prompt, chip label and checklist line is an i18n template id in both `web/src/i18n/de.json` and `fr.json`.

## v2 (needs team agreement): automatic section detection

Replace the tap-to-label chips with a `classify` call that reads the printed headings. They're large and printed, so this is a cheap, reliable model task.

```
POST /classify-spread  (one image)  →  { left: Section, right: Section, quality: "ok" | "poor" }
Section = "personal" | "dtp_polio" | "mmr" | "tbe" | "influenza" | "other" | "unknown"
```

- Chips get pre-filled, and the pharmacist only corrects them.
- `quality: "poor"` (blurred, cut off, dark) asks for a retake straight away.
- This is a new shape, so add it to `contracts/models.py`, `contracts/examples/`, `web/src/api/contracts.ts` and the API together.

## Test cases from the pack

- **B2 Rochat:** French, two spreads.
- **B1 / B3:** three spreads in different orders.
- **B4 Furrer:** the faded "other" entry (`?.06.2013 Dukor… 2x`) must stay unreadable on the confirm screen, not guessed.
