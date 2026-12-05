# Counter assistant, document search and update check

**Principle: AI reads public law, rules read the patient, nothing is kept.**
Decisions (due, dates, coverage, "may vaccinate here") always come from the rules
engine. Language models only (a) search and explain public documents and
(b) read booklet images (WP3). Patient data never reaches a model except in the
booklet reader, which uses zero-retention or local models.

## 1. Ingest and search index (WP2, `assistant/`)
- Any new PDF or Excel → text per page with `doc_id`, version and date (generalise
  `scripts/extract_sources.py`; Markdown in `GSK Data/markdown/` stays an agent-reading aid).
- Search over all pages: keyword (BM25) first, semantic search optional. ~350 pages
  today, so no vector database needed. Index **only public documents** (BAG, KLV,
  cantonal texts); not the booklets, not GSK's compiled table.
- Uses: rule-drafting help for WP1 (passages + exact quotes, human-checked,
  `test_quotes.py` proves them), the question panel, and the update check below.

## 2. Update check (WP2)
When a document gets a new version, compare it page by page with the old one and
list every rule whose cited page changed (`rule id → doc, page`). Those rules are
re-reviewed and the golden cases re-run before release.
Demo: load a changed document → affected rules flagged → tests re-run.

Built as one path for all new data (`scripts/update_data.py`, README "Updating the data"):
1. **Stage** into `data/staging/` (same steps as `make data`, never `data/generated`). A new
   PDF needs a new version string in the metadata (or `--version`); same version + changed
   text is refused. A new metadata row is a new document.
2. **Report** (`data/staging/REPORT.md`, deterministic): PDF update check
   (`quote_missing` / `quote_moved` / `page_changed` → rule ids, `assistant/update_check.py`),
   cantonal table row by row (`CANTON|Vaccine` → canton flags and rules), new or removed
   documents, golden cases before → after.
3. **Promote** only when every finding is reviewed (citation updated, or key + initials in
   `REVIEWED.txt`) and `pytest -q` passes against staging (`NAV_DATA_DIR`). The old data stays
   in `data/previous/` for `--rollback`. Restart the API to load it; `data_version` in
   `/api/health` and in every answer says which data answered.

What the assistant may search follows the metadata: documents marked `Public: yes` (no
column: the D-prefix rule, `sources.store.is_public`). The GSK table (T01) and the booklets
are never indexed, whatever the sheet says. Optional: `python scripts/fetch_sources.py`
downloads each public document from its Source URL (download only, never T01) and reports
which changed.

## 3. Counter assistant (WP2 backend, WP4 UI)
For the pharmacist's extra questions at the counter.

1. **Route rule questions to the rules.** "Can she get flu and shingles today?",
   "When is dose 2?", "May I give it here?" → answered by the engine (schedule,
   co-administration, canton), with sources. Only knowledge questions ("Why is RSV
   not covered?") go to the model.
2. **The app writes the patient context, coarsened.** Built from session facts, never
   typed: age band (e.g. 65–69), relative times ("dose 1 about 2 months ago"),
   vaccines, pharmacy canton. Never name, birthdate, address, exact dates, lot numbers.
3. **Scrub the typed question locally, before sending:**
   - exact match on the session's known values (name and birthdate from the booklet's
     first page, dates and lot numbers from the history) → `[NAME]`, `[DATE]`, `[LOT]`;
   - patterns: dates, phone numbers, AHV/AVS numbers, insurance numbers, e-mail;
   Deterministic code, no model, unit-tested. This layer stays, whatever is added on top.
   - **Layer 2, local detection model (next):** catches personal data the session doesn't
     know about (a spouse's or doctor's name, a street, an employer). Runs on the
     pharmacy's machine only, so the model itself leaks nothing. Options: GLiNER (small
     open NER model with PII variants, DE/FR, CPU, a few hundred MB) or Microsoft Presidio
     (open-source anonymiser: model + patterns + custom recognisers). Hits become
     placeholders like layer 1 and show up in the preview's redactions.
   - **Layer 3, optional local rewrite:** a small local language model (~3B via Ollama)
     turns the scrubbed question into a general form ("a patient aged 65–69 with shingles
     dose 1 about two months ago …"). Least predictable step: runs after layers 1–2, and
     its output must still pass layers 1–2 again before the preview.
   - **Fail closed:** if a local model isn't running, fall back to layer 1 + preview and
     say so in the UI; never send text that skipped a configured layer.
4. **Preview:** the UI shows "This is what leaves the pharmacy" (the exact outgoing
   text) with a Send button. Nothing is sent without it.
5. **Answer only from retrieved passages, with citations.** No passage found → "I don't
   know, check the product information". Never answers "may I vaccinate"; points to
   the result card instead. Model: zero-retention API (CH/EU) or a local model. No
   logs of questions or answers.

## 4. API (proposal, WP2)
- `POST /assistant/search {query}` → passages `{doc_id, page, quote, version}`.
- `POST /assistant/prepare {question, facts}` → `{route: "rules"|"model", outgoing_text, redactions[]}`
  (scrub + coarsen; nothing sent yet).
- `POST /assistant/ask {outgoing_text}` → `{answer, summary?, citations[]}`.
  Only accepts text produced by `/prepare`. Stateless; nothing stored.

## Hackathon scope
Must: search panel with passages (1), routing (3.1), coarse context (3.2), exact-match
and pattern scrubbing (3.3), preview (3.4). Should: update check (2). Next: local detection
model (layer 2, GLiNER or Presidio). Stretch: local rewrite (layer 3), semantic search,
a local model for the answers.

Pitch line for layer 2: *"Personal data is detected by a model that runs on the
pharmacy's own machine, so it never leaves."*

Pitch line: *"The assistant gets the question, never the patient."*
