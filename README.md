# elizabeth-homies

Hackathon project: **Trusted Vaccine Navigator** (GSK case, START Hack League Zürich 2026).

## About

From 1 January 2027 Swiss pharmacists can give Art. 12a KLV vaccinations without a
prescription, but each canton decides what its pharmacies may give. The navigator
answers at the counter in under 30 seconds: due or not, allowed in this pharmacy
or doctor needed, covered or not, and why, with the exact source passage.

**Principles:** every decision is an explicit rule with a verbatim source; no
language model decides anything; nothing about the patient is stored; the canton
is the pharmacy's, not the patient's. *Every answer has a receipt.*

## Data

The GSK data pack for the *Trusted Vaccine Navigator* case is in [`GSK Data/`](GSK%20Data/). For readable Markdown versions of the official PDFs, with page markers for citations, start at [`GSK Data/markdown/README.md`](GSK%20Data/markdown/README.md). The pack is team-internal, so don't share it outside this repo.

## Specs

- **[docs/guided-scan.md](docs/guided-scan.md):** proposal for the booklet upload step (WP4): first double page fixed, the rest in any order with a checklist. Built on the existing `contracts/`.

## For AI agents (Claude Code, Copilot, Cursor, …)

To save tokens, **read the Markdown versions in [`GSK Data/markdown/`](GSK%20Data/markdown/), not the PDFs.** A PDF loads as page images plus text, so it costs a lot more tokens than the same content as Markdown.

- Start with [`GSK Data/markdown/README.md`](GSK%20Data/markdown/README.md). It says which document answers which question, so you only open the one you need.
- Most files are small, but `BAG_Schweizerischer_Impfplan_2026_DE.md` is about 230 KB. Search it (`grep`) or read it in sections instead of loading it whole.
- Cite sources by file name and the `<!-- page N -->` marker above the passage. That page number matches the PDF.
- Open a PDF only to check a specific page: a garbled table, a figure (figures aren't in the Markdown), or a colour-coded cell.
- If you change or add a PDF, regenerate everything derived from it with `make data` (see Getting started).

## Team

- _Name — role (WP1 rules / WP2 cantons + API / WP3 booklet reader / WP4 interface + pitch)_

## Getting started

```bash
git clone https://github.com/isabellafmv/elizabeth-homies.git
cd elizabeth-homies

# 1. Data pack (never committed): copy GSK_Data_Pack/ into data/raw/
#    Needs Python 3.11+, Node 22+, and poppler (brew install poppler / apt install poppler-utils).
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,data]"
(cd web && npm install)

# 2. Everything derived from the pack, in one command (checks the tools first):
make data          # = python scripts/make_data.py data/raw/GSK_Data_Pack
#    data/generated/sources.json   text per PDF page; quotes are checked against it (poppler)
#    data/generated/cantons.json   the cantonal table
#    GSK Data/markdown/*.md        readable copies with page markers (pymupdf4llm)
#    web/src/api/fixtures/*.json   engine answers for mock mode (also: make fixtures)

# 3. Test (golden, quote and fixture tests skip until step 2 has run)
pytest -q                          # or: make check (adds web build, lint, i18n)

# 4. Run: one process. The API is under /api, the built UI at /.
(cd web && npm run build) && uvicorn api.main:app     # http://localhost:8000, API docs at /docs

#    Development, with hot reload on both sides (same-origin through the Vite proxy):
uvicorn api.main:app --reload      # API on :8000
cd web && npm run dev              # http://localhost:5173, proxies /api/* to :8000
cd web && npm run dev:mock         # UI without the API: engine answers recorded for the 3 demo cases
cd web && npm run gen:types        # web/src/api/openapi.ts from the API schema (no server needed)

#    No CORS is needed in either mode. A UI hosted elsewhere must be allowed
#    explicitly: CORS_ORIGINS=https://ui.example.org uvicorn api.main:app
```

## Updating the data

New official data (a new BAG/KLV PDF version, a new cantonal table, a new document) never
goes live unreviewed. Three steps; `make data` stays the developer's full rebuild.

```bash
# 1. Stage: builds data/staging (sources.json, cantons.json, mock fixtures, Markdown of new PDFs)
#    and data/staging/REPORT.md. data/generated is not touched. Exit 0 nothing affected,
#    1 review needed, 2 build error.
python scripts/update_data.py --pdf D02=~/Downloads/KLV_2027-07.pdf --version D02="Version of 01.07.2027"
python scripts/update_data.py --table ~/Downloads/02_Cantonal_table.xlsx
python scripts/update_data.py --pack ~/Downloads/GSK_Data_Pack_v2       # a whole new pack
#    (or: make update ARGS='…'; optional: make fetch downloads the public documents and says which changed)

# 2. Review data/staging/REPORT.md: cited passages whose page changed or whose quote is gone
#    (→ rule ids), changed canton|vaccine rows (→ canton flags/rules), new documents, and the
#    golden cases whose answer changed (before → after). Fix quotes/pages in the rule files,
#    update golden `expect`s where the new answer is right, and sign off the rest in
#    data/staging/REVIEWED.txt, one key per line + your initials:  ZH|Influenza  IMV

# 3. Promote: refuses unless everything is reviewed and `pytest -q` passes against staging.
python scripts/update_data.py --promote      # make promote; data/generated → data/previous
python scripts/update_data.py --rollback     # make rollback
```

- **Versions.** A changed PDF needs a new `Date / version` in `04_Sources_metadata.xlsx` (or
  `--version DOC_ID=…`, written into the pack's metadata on promote); a changed text under the
  same version is refused. A new row in the metadata is a new document.
- **Patient information sources (P01–P19).** `sources/extra/sources_extra.yaml` adds public
  BAG/EKIF recommendation documents (DE P01–P09, FR P11–P19) to the pack's metadata, because the
  pack has no per-vaccine side-effect source. They go through the same build (sources.json, quote
  check, assistant search, update check). Update one with `--pdf P05=new.pdf --version P05=…`.
  Only public documents downloaded from bag.admin.ch; nothing from the data pack.
- **Search.** The counter assistant searches every document marked `Public: yes` in the
  metadata (no column: the D-prefix rule). Never the cantonal table (T01) or the booklets.
- **Audit.** `data/generated/VERSION.json` holds `data_version` (date + content hash) and each
  document's version. `/api/health` and every `EvaluateResponse` carry `data_version` next to
  `rules_version`; the result page shows both. No patient data.
- **Running app.** The API is stateless and reads the data once: **restart it** after promote
  or rollback (the search index is rebuilt at startup). There is no reload endpoint.
- **Rule files changed** during the review? Bump `RULES_VERSION` in `engine/config.py` by hand
  (promote reminds you), then `make fixtures`.
- `python scripts/check_updates.py --demo` (pitch) still shows the PDF part alone;
  `python scripts/update_data.py --demo` stages a simulated update (D03 amended, two Zurich
  rows changed) with the full report. A demo build can never be promoted.

## Tech stack

Python (FastAPI + Pydantic, stateless, no database) and TypeScript (React + Vite).
Rules are YAML, one file per vaccine; a schedule type picks a small Python handler.
DE/FR/EN/IT text from fixed templates. One process in production: FastAPI serves the API
under `/api` and the built UI at `/`.

## Where AI is used (and where not)

| Part | Uses AI? | Sees patient data? |
|---|---|---|
| Rules engine, canton layer (every verdict) | No | Yes, in memory only |
| Booklet reader (WP3) | Yes, reads images | Yes: zero-retention or local model, images dropped |
| Document search (BM25) | No | No |
| Counter assistant: scrubbing (layers 2–3) | Yes, local models only (`ASSISTANT_DETECTOR`, `ASSISTANT_REWRITER`) | Only the typed question, on the API's own machine |
| Counter assistant: answer from the documents (`ASSISTANT_LLM=openrouter`, off by default) | Yes, via OpenRouter, zero data retention enforced per request; up to 3 rounds of searching the public documents | No: only the scrubbed question line (shown with the answer) plus public passages. No facts, history, age band or canton |
| Rule drafting (team, at build time) | Yes, as a helper | No; every quote verified by tests |

The model may search the documents (locally, BM25) up to three rounds, then answers with
sources. It never decides anything: every sentence must cite a passage that was sent, the answer
is dropped if it reads like a rule answer (permission, schedule, due, coverage, co-administration),
and the verbatim passages it cites are always shown below it.

**Model choice (checked 05.12.2026 against OpenRouter's public `/endpoints/zdr` list):**
`mistralai/mistral-small-2603`, pinned to the provider `mistral` (Mistral's own API, Mistral AI,
Paris) with `provider.only` and no fallbacks; listed as zero-data-retention, ~99 % uptime over
the last day, no safety retention, $0.15 / $0.60 per million tokens (well under 0.1 cent per question).
Chosen for speed: up to three calls must fit in 18 s, so the small model beats Mistral Large;
a 3-sentence answer from given passages doesn't need more, and a bad answer is dropped by the
validation. It is a European provider's own endpoint and handles DE/FR/IT/EN questions.
Override with `OPENROUTER_MODEL` / `OPENROUTER_PROVIDER` (e.g. `mistralai/mistral-large-2512`,
same provider, better answers, slower).

**Answer time:** question → answer within 30 s in the worst case: the local rewrite (layer 3) is
capped at 8 s, all model rounds together at 18 s (≤ 8 s per call, cut off hard). Usually one round
is enough: the model gets 5 passages up front and answers in at most 200 tokens. The local models
(GLiNER, Ollama) are loaded at startup, not on the first question.
Measured in [`docs/latency-study/`](docs/latency-study/index.html) (`python scripts/latency_study.py`):
11 questions × 6 scenarios through the real API, model timings simulated; slowest run 23.0 s,
including the worst case of a slow rewrite plus a model that keeps searching.

![Latency study: all runs under 30 s](docs/latency-study/chart.png) Setup: [`.env.example`](.env.example).
The default endpoint `openrouter.ai` may route outside Europe; for production set
`OPENROUTER_BASE_URL=https://eu.openrouter.ai/api/v1` (EU/EEA, UK, Switzerland; Business plan).

Details: [`docs/counter-assistant.md`](docs/counter-assistant.md), [`api/PRIVACY.md`](api/PRIVACY.md).
Pitch: *AI reads public law, rules read your patient, nothing is kept.*

## Layout and owners

| Folder | What | Owner |
|---|---|---|
| `contracts/` | Shared data shapes (Pydantic) + one JSON example each in `examples/`. Change only together. | all |
| `engine/` | Medical + insurance rules. `rules/*.yaml`, one file per vaccine; `_hard_stops.yaml` first; `_coadministration.yaml`; schedule handlers in `evaluate.py`. | WP1 |
| `cantons/` | Pharmacy canton permission, min. age, follow-up-only, conflict/confidence flags. | WP2 |
| `sources/` | Source text per page; enriches citations; quote check. | WP2 |
| `api/` | `service.py` merges WP1 + WP2 (+ co-administration); `main.py` is the stateless HTTP layer under `/api` (`/api/evaluate`, `/api/read-booklet`, `/api/assistant/*`) and serves `web/dist` at `/`. | WP2 |
| `reader/` | Booklet reader interface, adapters (`mock`, `hosted`, `local`), `normalize.py`, product/page maps, `ground_truth/`. | WP3 |
| `web/` | Counter UI, result card, Show calculation, DE/FR/EN/IT templates, patient explainer. Types generated from the API; mock mode replays recorded engine answers. | WP4 |
| `tests/golden/` | One YAML per case: request + expected answer. Target list in its README. | all |
| `assistant/` | Document search, scrubber (layers 1–3), routing, update check for the counter assistant. | WP2 |
| `docs/` | Design notes (`counter-assistant.md`). | all |
| `scripts/` | `make_data.py` (data pack → `data/generated/*.json`, Markdown, fixtures), `update_data.py` (stage → report → promote new data), `fetch_sources.py`, `dump_openapi.py`, `dump_demo_fixtures.py`. | WP2 |
| `context/` | Planning notes. | — |

## Where each work package starts

Agents (and humans): read `CLAUDE.md` (same as `AGENTS.md`) first, then the README in your package's folder.
For an overview of all four packages, their owners and where they meet, see [`WORK_PACKAGES.md`](WORK_PACKAGES.md).

- **WP1 rules:** six vaccines are built; `tbe.yaml` and `meningococcal.yaml` are next (`engine/README.md`). Add reason ids to all four `web/src/i18n/*.json`, a golden case per rule, then `make fixtures`. `pytest -q` checks quotes, templates, goldens and fixtures.
- **WP2 cantons + API:** `cantons/lookup.py` (conflict resolver, GR follow-up logic, confidence flags), `sources/store.py`, `api/service.py`. Ticking off the WP2 rows in `tests/golden/README.md` is the done check.
- **WP3 reader:** transcribe `reader/ground_truth/B1…B5.yaml` first, then build `reader/adapters/hosted.py` and `local.py`. Shared clean-up goes in `reader/normalize.py`. `READER=mock|samples|local|hosted` picks the adapter for `/read-booklet`; `local` (Dominik's vision reader, Ollama) is wired in through `reader/booklet_map.py`.
- **WP4 interface:** `npm run dev:mock` runs the three demo cases on answers recorded from the real engine (`web/src/api/fixtures/`). All text through `t()`; types from `npm run gen:types`.

## Writing a rule (WP1)

Indications are checked top to bottom; the first rule whose conditions are all
true wins; if a condition's fact is unknown the engine stops and returns it in
`missing_facts` (the UI asks it). `schedule.type` picks how the next date is
worked out: `series`, `seasonal` (influenza, COVID-19), `booster` (dT: the age at
the last dose sets the interval) or `multi` (meningococcal ACWY + B). Every rule lists citation ids; every citation is
`{doc_id, page, quote}` and `tests/test_quotes.py` fails if the quote isn't on
that page of the PDF. Reason texts are template ids (e.g. `hz_recommended_65`)
rendered from `web/src/i18n/{de,fr,en,it}.json`; `tests/test_i18n.py` fails if a
language is missing one. Details: `engine/README.md`.

## Status

WP1 rules exist for **all eight vaccines** (indication, hard stops, OKP coverage,
schedule with Show calculation steps; seasonal flu/COVID-19, dT boosters by age at
the last dose, tetanus after injury). Canton permission incl. NE min. age 65 (WP2).
Some branches ask for facts that are not in `PatientFacts` yet (TBE exposure,
specific risk lists): see "Facts the rules ask for" in `engine/README.md`.

Note for WP1 from the booklets: B2 Rochat's last dT was 07.09.2004 at age 45, so
the 20-year booster was due in 2024 (D01: 25–64 every 20 years, from 65 every 10).

## Demo

_Link to a demo, slides or screenshots._
