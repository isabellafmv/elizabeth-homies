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
   "When is dose 2?", "May I give it here?", "Kann ich ihr die Grippeimpfung geben?" →
   answered by the engine (schedule, co-administration, canton), with sources: `prepare`
   returns the result card (`answers`) of each vaccine named, for the session's patient at
   this pharmacy (no vaccine named or no canton: "see the result card"). The model may add
   the background from the documents (e.g. the flu season), never the verdict.
   **Which vaccines at all** ("Was muss eine 65-jährige Frau für Impfungen haben?", "Welche
   Impfungen sind generell notwendig?", in DE/FR/EN/IT; `route.overview`, topic `overview`): no
   model, nothing sent (a model's 3-sentence list left vaccines out). An age in the question → the
   engine's card for each of the eight for an example person of that age with no documented
   vaccinations (`example_facts`; the UI evaluates the cards with these and asks nothing into the
   session, it lists what they depend on). No age, patient in the session → that patient's eight
   cards. Neither → "Für welches Alter?"; a follow-up ("65", "und Covid?", "und für einen
   30-jährigen Mann?") continues it. Travel and pregnancy questions stay with the documents.
   The overview is for a plain age (and a plain chronic illness, "mit Diabetes": the cards say what
   depends on it); a condition, a job, contacts, reporting or the plan's changes go to the documents.
   A rule question that names no vaccine ("Darf ich diese Impfung hier geben?") asks which one
   (`assistant_rules_which_vaccine`); the answer ("Grippe") continues it.

   **Which vaccinations for a condition** ("Welche Impfungen bei chronischer Lebererkrankung?",
   DE/FR/EN/IT; `assistant/risk_table.py`, topic `risk_table`): Impfplan Tabelle 5 (D01 pp. 33-34,
   part a, 30 rows) as data in `assistant/risk_table.yaml`, read from the PDF page images and
   checked against the Markdown (which merges the RSV and Pertussis columns). Each row cites its
   condition verbatim (`tests/test_quotes.py`); the answer is the rows the question names, the
   vaccinations as template ids, "×*" as "Krankheitsstadium beachten", and the table's remarks (age
   and stage vary; basic and complementary vaccinations apply too). No model, nothing sent: the
   extracted page text scatters the table's marks, so a model's answer from it could not be checked.
   A row's words ("COPD", "Leberzirrhose") pick that row, a group's words ("Lungenerkrankung") all
   its rows. With an age ("65-jährig mit Diabetes") the overview's cards come with the row.
   Part b (pregnancy, premature birth) is left to the documents, which give the timing.

   **Search for the model's rounds** (`service.SEARCH_K`): each search the model asks for returns 5
   passages (was 3, which left 1-2 new ones after duplicates). `search.SYNONYMS` maps the counter's
   words to the plan's ("kein Impfausweis" -> "dokumentiert", "Kontraindikation" ->
   "Vorsichtsmassnahmen", "Antikoagulanzien" -> "Blutungsneigung").

   **Always a written sentence** (`service.ask`, checked offline for 100 pharmacists' questions in
   `tests/assistant_pharmacist_questions.yaml`). Fixed notes, no model deciding:
   - `assistant_needs_context`: the chat's first question points at something not named ("diese
     Impfung", "die zitierte Passage", "this vaccine"). Nothing is sent: asked about "dieser Impfung",
     the model had answered about Mpox.
   - `assistant_see_product_info`: storage, cold chain, reconstitution, expiry, a wrong or partial dose,
     interactions, ingredients: the product information answers these. Nothing is sent (the model's
     general knowledge had said "25 °C für 72 Stunden"); the closest passages are shown.
   - `assistant_no_answer_written`: no checked answer is left ("Das kann ich leider nicht sicher
     sagen"), with the closest passages. Not without a model: there the passages are the answer.
   The checks also drop a fragment (under 4 words), a first sentence that leans on a dropped one
   ("Zudem …", "Dies gilt …") and a sentence in French taken from a French document. A tie in
   language detection is German ("Belegt die Quelle …": "quelle" is also French).
2. **No patient context is sent.** An earlier version added a coarse context line (age band,
   canton, dose counts) to the outgoing text. It is gone: the outgoing text is only the scrubbed
   question line, so the preview shows exactly what leaves. (`scrub.coarse_context` remains,
   unused, should a local model ever need it.)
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
4. **Sent at once, shown with the answer** (team decision 2026-12-05, replaces the Send
   button): only the scrubbed question leaves, so the UI asks right away and shows "What was
   sent (no patient data, n items removed)" under the answer, redactions highlighted. If a
   privacy layer is down, there is no token and nothing is sent (fail closed).
5. **Answer from retrieved passages, with citations, when the documents answer.** Otherwise
   a general-knowledge answer, labelled "AI general knowledge, not backed by the official
   sources: please check", without sources (step 6); if the model isn't sure, "I don't know".
   Never answers "may I vaccinate": that is the result card (step 1).
   **Same-visit questions are answered by the rules right away** (`prepare`, nothing is sent):
   two or more vaccines named ("Grippe mit Covid", "flu and covid", "les deux") → one
   `CoadminNote` per pair from `engine/rules/_coadministration.yaml`: a pair a source names, else
   the general rule for non-live vaccines (D01 p.43), else `unknown` ("I don't know, check the
   product information"). None named ("Was kann ich zusammen impfen?") → the pairs a source
   names, plus a line that the general rule covers the rest.
6. **Generate step (optional, `ASSISTANT_LLM=openrouter`, `assistant/llm.py: research`).** After Send,
   a model looks for the answer in the documents, in at most **3 rounds** (3 model calls):
   - Round 1: the question + the passages BM25 found for it (possibly none). The model answers
     with citations, replies `NO_ANSWER`, or asks `SEARCH: <German terms>`. The search runs
     locally (BM25); only the new passages go back, numbered on (`[P4]`, ...). In round 3 it
     may no longer search. If it answers, the answer is shown with **exactly the passages it
     cites**, renumbered `[P1]..`; otherwise all passages found are shown (or "I don't know").
   - **Sent:** the scrubbed question line of the signed outgoing text + public passages as
     `[P1]..[Pn]` + the model's own search requests, a fixed system prompt, `temperature: 0`,
     no streaming, at most 8 s per call and **18 s for all rounds together** (`llm.BUDGET_S`;
     a call is cut off at its limit, and a round is not started with under 3 s left), so
     `/ask` answers within 30 s,
     `provider: {zdr: true, data_collection: "deny", only: ["mistral"], allow_fallbacks: false}`.
     **Not sent:** PatientFacts, history, session values, names, dates, the context line.
   - **Prompt:** if the passages answer, answer only from them and cite every sentence; at most
     3 sentences, in German; never whether this patient should/may/can be vaccinated, when, or
     whether it's covered (general facts behind it, as the documents state them, are fine);
     search with `SEARCH:` while allowed; if the documents don't answer, `GENERAL: <answer>`
     from reliable general medical knowledge, no citations, no invented figures; if unsure,
     exactly `NO_ANSWER`.
   - **Validated deterministically** (`assistant/service.py: validate_summary`): dropped on
     `NO_ANSWER`, empty, a sentence without a citation, a citation id not sent, more than 3
     sentences, wording the router reads as a rule answer (permission, schedule, due, coverage,
     co-administration), or a sentence its cited passages don't support (`grounded()`): every
     number, also as a word ("zwei" = 2), must occur in a sentence of the cited passages that
     shares at least 2 of its content words ("FSME alle 5 Jahre" is not grounded by a "5"
     elsewhere in the passage), and a German sentence must share at least 60 % of its content
     words with them; a sentence with nothing checkable ("Ein Satz [P1].") or starting mid-sentence
     is not grounded. A sentence without a citation, not supported or with rule wording is
     dropped and the checked sentences are kept, at most 3 (`ok_partial`); a wrong citation id
     anywhere drops the whole answer.
   - **Acute reactions** (`service.EMERGENCY`: "Was tun bei Anaphylaxie / Ohnmacht?", emergency,
     adrenaline): no model call, the passages plus the fixed note `assistant_emergency` (pharmacy
     emergency plan, 144). Treatment is not in the documents, and a stitched summary
     ("bei Anaphylaxie verschieben") is dangerous.
   - **RSV vaccination vs. infants' antibodies** (`service.rsv_adults`): an RSV question that is not
     about infants or antibodies does not stand on a passage only about the monoclonal antibodies
     (ranked last, not counted as on topic), and a sentence about infants only is dropped (one that
     is also about pregnancy stays).
   - **No product names** (`service.without_brands`, CLAUDE.md rule 6): a documents answer loses the
     product names it took from its passages ("Subunit-Impfstoff (Shingrix®)" -> "Subunit-Impfstoff");
     a sentence that would be left broken is dropped. The quoted passages stay verbatim.
   - **Sources first** (`service.cite_from`): an uncited answer (`GENERAL:`) is checked sentence by
     sentence against the passages sent; a sentence a passage supports gets that citation, the rest
     is dropped, and the result is a documents answer. **A question about one of the eight vaccines
     gets a sourced answer where the passages support it**; otherwise no answer, the note
     `assistant_no_sourced_answer` ("I don't know") and the closest passages: general knowledge
     about one of the eight vaccines can contradict the documents ("Covid: 4 Wochen" vs. 6 months).
   - **Search prefers the vaccine asked about** (`service._passages`): passages naming it come
     first; in an answer, sources that don't name it are removed from each sentence, which must
     still stand on the rest (`service.on_topic`).
   - **Agreement score** (`service.support`, `AskResponse.parts` / `score`): every sentence shown gets
     0–100 %, the share of its content words and numbers found in its sources (cited passages; for
     a general answer, the best passage found). Computed, never the model's own estimate. The
     answer's score is its weakest sentence. UI: green ≥ 80, amber ≥ 50, red below.
   - **General answers** (`GENERAL:`, `service.check_general`), only for a question that names none
     of the eight vaccines and when no passage supports any sentence (e.g. how a vaccine works): labelled, scored against the passages found (shown for
     checking), shown with
     `summary_source: "general"` and no passages, only if at most 3 sentences / 600 characters,
     no citations (it was given none that fit), no product or brand names (CLAUDE.md rule 6) and
     no rule wording. A `GENERAL:` reply that does cite passages is checked as a documents answer.
   - **On topic:** a question naming a vaccine keeps only sentences whose cited passages name
     that vaccine (`service.on_topic`): a sentence true for another vaccine is dropped. They can't be checked
     against a source, hence the label.
   - **Language:** the model answers in German, the documents' language, so the check above
     can compare words. A question in French, English or Italian is first put into German
     (`llm.to_german`: gets only the scrubbed question already shown as sent; kept as asked if
     the reply is not one plain line or changes a placeholder) and then takes exactly the German
     path (search, answer, checks), so it gets the same answer as in German. A last call
     (`llm.translate`) gets ONLY the checked German summary and translates it; the translation is
     shown only if it has the same sentences, citations and numbers and no rule wording
     (`service.translation_matches`), else the German is shown with `assistant_summary_in_german`.
   - **Question catalogue** (`tests/assistant_eval.yaml`, ~120 questions, a third unanswerable on
     purpose): routing checked offline (`tests/test_assistant_eval.py`); with a key,
     `python scripts/eval_assistant.py [catalogue.yaml]` fails if the model shows an answer to a question
     the documents don't answer. A failed call (timeout, HTTP error, bad host, no key) shows "summary
     unavailable"; the passages are shown either way.
   - **Where it runs:** OpenRouter, ZDR enforced on every request. `openrouter.ai` (default) may
     route outside Europe; production sets `OPENROUTER_BASE_URL=https://eu.openrouter.ai/api/v1`
     (in-region EU/EEA, UK, CH; Business plan). No other host is accepted. No logs on our side.

7. **Chat** (UI): questions and answers stay one after another in the panel (component state
   only, never stored; "Clear session" empties it). `prepare` gets the chat's earlier questions
   (`previous`): a question that names no vaccine takes the last one named ("und wie viele
   Dosen?"), and a short follow-up of a rule question is the same rule question for its
   vaccines ("und Covid?" after "Darf ich ihr Grippe geben?"). The model gets up to 3 earlier
   questions as `Earlier question:` lines, scrubbed like the question, for context only; no
   other line may leave (`llm.question_line`). A fact the rule answer still needs (e.g.
   chronic illness) is asked in the chat with yes / no; the answer goes into the session, so
   the cards in the chat and on the result screen are evaluated again.

## 4. API (proposal, WP2)
- `POST /assistant/search {query}` → passages `{doc_id, page, quote, version}`.
- `POST /assistant/prepare {question, facts}` → `{route: "rules"|"model", outgoing_text, redactions[]}`
  (scrub + coarsen; nothing sent yet).
- `POST /assistant/ask {outgoing_text, token}` → `{answer, citations[], summary?, model, summary_note?}`.
  Only accepts text produced by `/prepare`. Stateless; nothing stored. (All paths are served under `/api`.)

## Hackathon scope
Must: search panel with passages (1), routing (3.1), coarse context (3.2), exact-match
and pattern scrubbing (3.3), preview (3.4). Should: update check (2). Next: local detection
model (layer 2, GLiNER or Presidio). Stretch: local rewrite (layer 3), semantic search,
a local model for the answers.

Pitch line for layer 2: *"Personal data is detected by a model that runs on the
pharmacy's own machine, so it never leaves."*

Pitch line: *"The assistant gets the question, never the patient."*
