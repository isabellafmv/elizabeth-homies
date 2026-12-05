# cantons/ + sources/ + api/ + scripts/ — WP2: canton layer, sources, API

**Goal:** answer "may this pharmacy (its canton) give it here?", back every claim
with an exact source, merge WP1 + WP2 into `VaccineAnswer`, and keep the test runner green.

## Files
- `scripts/make_data.py` (`make data`) runs everything below plus the Markdown copies and the mock fixtures, after checking the tools. Developer's full rebuild into `data/generated`.
- `scripts/update_data.py` (`make update` → review `data/staging/REPORT.md` → `make promote`; `make rollback`): new data (PDF version, cantonal table, new document) built into `data/staging`, impact report, review + test gate, then live. Same build steps (`extract_sources.build`, `build_cantons.build` take an output dir). README "Updating the data".
- `scripts/fetch_sources.py` (`make fetch`, optional): downloads the public documents from their Source URL and reports which changed. Never T01.
- `scripts/build_cantons.py` → `data/generated/cantons.json` (208 rows keyed `CANTON|Vaccine name` + `national_2027`).
- `scripts/extract_sources.py` → `data/generated/sources.json` (PDF text per page, needs poppler `pdftotext`).
- `scripts/dump_openapi.py` → the API schema for `npm run gen:types`; `scripts/dump_demo_fixtures.py` → `web/src/api/fixtures/`.
- `cantons/lookup.py` — `permission(canton, vaccine, facts) -> CantonResult`.
- `sources/store.py` — `enrich()` adds title/version/url to citations; `quote_found()` backs `test_quotes.py`.
- `api/service.py` — merges engine + canton, sets `may_vaccinate_here`, adds co-administration answers across the due vaccines, dedups citations, orders `next_questions`.
- `api/main.py` — stateless FastAPI under `/api`: `GET /api/health`, `POST /api/evaluate`, `POST /api/read-booklet`, `/api/assistant/*`; serves `web/dist` at `/` when built. No CORS unless `CORS_ORIGINS` is set.

## How it decides (`cantons/lookup.py: assess()`)
1. **Row lookup** in `cantons.json` by `CANTON|Vaccine` (the pharmacy's canton). No row → `uncertain`, low confidence.
2. **Precedence** (`flags.yaml: precedence`): official document > cantonal text > pharmaSuisse. The table's
   "Pharmacist may vaccinate" column holds the cantonal decision; when pharmaSuisse disagrees
   (NE pneumococcal, meningococcal, shingles age), the answer adds a `canton_conflict_*` reason and cites
   both the table row (T01) and D04 p.1 ("Es gelten übergeordnet immer die kantonalen Bestimmungen.").
3. **Confidence flags** (`flags.yaml`): GL (2020 text), AI + JU (pharmaSuisse only), GE (pre-2027
   prescription text), NE (sources disagree), plus every row whose Status says "pharmaSuisse only",
   "older cantonal text" or "cantonal text is general" → `low_confidence` + a `canton_conf_*` reason
   ("check with the cantonal pharmacist"). Each flag quotes its table cell verbatim.
4. **Follow-up only** (GR dTpa, pneumococcal, meningococcal): an earlier dose in `facts.history`
   (readable, confidence ≥ `MIN_READ_CONFIDENCE` and no reader flag, or confirmed; `engine/facts.py: usable`) → `allowed`; an unclear entry → `uncertain`; none → `follow_up_only`
   (first dose by a doctor), and `has_record` is asked if unknown.
5. **Minimum age**: below it → `below_min_age`; age unknown → `age` goes to `missing_facts`.

`api/service.py` merges the verdict into the `VaccineAnswer`: reasons, citations (deduplicated), missing
facts, `rule_ids`. `may_vaccinate_here` needs a due status, `allowed`, no open question and no postpone stop (acute illness today).
Low confidence does not block "yes"; it adds the "check with the cantonal pharmacist" reason.

Citations from the table use `doc_id: T01`, no page; `sources.store.quote_found` checks that the quote sits
inside one table cell. `tests/test_cantons.py` checks every citation of all 208 rows.

Privacy: `api/PRIVACY.md` (no persistence, no patient data in logs, `Cache-Control: no-store`, Swiss hosting plan).

After changing `scripts/build_cantons.py`, rebuild: `make data` (or just `python scripts/build_cantons.py data/raw/GSK_Data_Pack`, then `make fixtures`).

**A new cantonal table** (a new freeze of `02_Cantonal_table.xlsx`): `python scripts/update_data.py --table PATH`.
REPORT.md lists every `CANTON|Vaccine` row whose permission, min. age, prescription, note, pharmaSuisse
cell, status, source or source date changed (old → new), the canton-level cells (`canton:XX`) and the rules
and `flags.yaml` flags each change can affect (e.g. `canton.min_age`, `canton.conf.pharmasuisse_only`, a canton
flag whose quote is no longer in its cell), and the golden cases whose answer changed. Sign off each row key in
`data/staging/REVIEWED.txt`, then `--promote`. Restart the API afterwards (`cantons.lookup.table()` is cached).

## Also owned by WP2: document search, update check, counter-assistant backend
Design: `docs/counter-assistant.md`. Built (`assistant/`, endpoints in `api/assistant.py`):
- `assistant/search.py`: BM25 over the public documents only (`Public: yes` in the metadata, or the D-prefix rule; never the booklets or T01), page level, index built at API startup,
  DE/FR/EN/IT question words mapped to the documents' German terms. Each hit is a verbatim slice of the page.
  `POST /api/assistant/search {query}`.
- `assistant/scrub.py`: session values by exact match (names and their parts, dates in every typed format,
  lots, addresses), then patterns (dates, AHV, phone, e-mail, insurance/long numbers, addresses, names after a
  title, lot numbers), exact ages → age band. Coarse context: age band, pharmacy canton, vaccines with dose
  counts and "about N months ago". Tests: `tests/test_scrub.py` with the five booklets.
- `assistant/route.py`: rule questions (permission, schedule, co-administration, due, coverage) never leave:
  they point to the result card. "Why …" and other knowledge questions go to the documents.
  `POST /api/assistant/prepare` returns the exact `outgoing_text`, its redactions and an HMAC token;
  `POST /api/assistant/ask` accepts only that text, unchanged, and answers with verbatim passages or
  "I don't know".
- `assistant/llm.py` (generate step, off by default: `ASSISTANT_LLM=openrouter`, see `.env.example`): `research()`
  gives a model on OpenRouter up to 3 rounds; it may reply `SEARCH: <terms>` (run locally through BM25, new passages
  sent numbered on) before answering in at most 3 sentences, every sentence citing `[Pn]`. Only the scrubbed question
  line and passages are sent (exact bodies in `llm.payload()` / `llm.follow_up()`, asserted by `tests/test_llm.py`).
  The answer is shown with exactly the passages it cites, renumbered. Time: ≤ 8 s per call, ≤ 18 s for all
  rounds (`BUDGET_S`, hard cut-off in a worker thread); with the layer-3 rewrite capped at 8 s
  (`rewrite.TIMEOUT_S`, model kept loaded) question → answer stays under 30 s. Round 1 gets 5 passages (`FIRST_K`). Every request carries
  `provider: {zdr: true, data_collection: "deny", only: ["mistral"]}`; only `openrouter.ai` / `eu.openrouter.ai` are
  accepted. `assistant/service.py: validate_summary()` drops it on NO_ANSWER, a sentence without a citation, an
  unknown citation id, more than 3 sentences, or rule-like wording (`route.rule_topic`). A failed call adds
  `summary_note: assistant_summary_unavailable`, keeping the passages found so far. `model` names the model only when a summary is shown.
- `/prepare` no longer adds the coarse context line (`scrub.coarse_context` stays, unused): the preview is exactly the
  question line that leaves.
- Scrubber layers 2 and 3 (`assistant/detect.py`, `assistant/rewrite.py`), off by default:
  - **Layer 2, local detection model:** `pip install -e '.[pii]'`, `python scripts/fetch_models.py` once, then
    `ASSISTANT_DETECTOR=gliner uvicorn api.main:app`. GLiNER (`urchade/gliner_multi_pii-v1`, multilingual PII,
    CPU, ~0.1 s per question, loaded at startup) runs from the local cache only (`local_files_only`). It catches
    names, streets, towns and employers the session doesn't know → `[NAME]`, `[ADDRESS]`, `[PLACE]`, `[ORG]`.
  - **Layer 3, local rewrite (stretch):** `ASSISTANT_REWRITER=ollama` (+ `ASSISTANT_OLLAMA_MODEL`, default
    `llama3.2:3b`). Localhost only; its output goes through layers 1 and 2 again.
  - **Fail closed:** a configured layer that can't run is reported `unavailable` in `layers`; the preview is shown
    but no token is issued, so nothing can be sent. Tests: `tests/test_layers.py`.
- Update check: `python scripts/check_updates.py --pdf D03=new.pdf` (or `--new file.json`, or `--demo`)
  lists every rule whose cited page changed, whose quote moved or vanished; exit 1 if any. It is step 2
  of `scripts/update_data.py`, which also diffs the cantonal table and the golden answers and gates promote.

**Next: local PII detection on top of the scrubber** (`docs/counter-assistant.md` §3.3, layers 2–3):
1. `assistant/pii_local.py`: GLiNER (PII variant, DE/FR) or Presidio, run locally; its hits become the same
   placeholders and `redactions` as `scrub.py`. Keep `scrub.py` as layer 1; the model only adds.
2. Fail closed: model not available → layer 1 + preview only, with a flag the UI shows.
3. Tests: names and places NOT in the session (spouse, doctor, street) get redacted; layer-1 tests stay green.
4. Optional layer 3: local ~3B model via Ollama rewrites the question generally; re-run layers 1–2 on its output.

Rules: no patient data in logs or files; don't add a database; the API stays stateless.
