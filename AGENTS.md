# Agent guide: Trusted Vaccine Navigator

Read this first, then the README in the folder of your work package.
Hackathon "today" is **2026-12-05** (`engine/config.py: TODAY`).

## What we build
A counter tool for Swiss pharmacists: for each of 8 vaccines, is it due, may
THIS pharmacy give it (its canton), is it covered (OKP), and why, with the
verbatim source passage. Full plan: `context/` (if present) and the README.

## Hard rules (judging is 70% accuracy + safety)
1. **No language model decides anything.** Every status, date, coverage and
   permission comes from explicit rules in YAML or Python. A model may only read
   booklet images (WP3) and, in the counter assistant, search/explain public documents
   or give a general-knowledge answer labelled as such, never about this patient's
   permission, due date or coverage (`docs/counter-assistant.md`).
2. **Every rule cites a verbatim quote** `{doc_id, page, quote}`. `tests/test_quotes.py`
   checks it is really on that PDF page. Never paraphrase a quote. Never invent one.
3. **Unknown → ask, never guess.** Missing facts go to `missing_facts`; unreadable
   booklet fields stay `null` with low confidence.
4. **No free text in answers.** Reasons and calculation steps are template ids +
   params, rendered from `web/src/i18n/{de,fr,en,it}.json`. Add every new id to ALL FOUR files.
5. **Nothing about the patient is stored or logged.** No database, no files, no
   localStorage, no patient data in logs. Images stay in memory. Patient data never
   goes to a model outside the booklet reader: assistant questions are scrubbed locally
   before sending (fail closed if a scrubbing layer is down), and what was sent is shown
   with the answer (team decision 2026-12-05, replaces the preview before sending).
6. **Vaccine level only, never brands** in recommendations. Products appear only as
   evidence read from a booklet.
7. **The canton is the pharmacy's** (`PharmacyProfile.canton`), not the patient's.
8. **The data pack stays internal.** It is committed once in `GSK Data/` (private
   repo); never upload it to public tools, repos or pages. `data/raw/` and
   `data/generated/` stay gitignored. Only the public official documents may be
   sent to a model API.

## Map (one owner per folder; stay in yours)
| Folder | Owner | Start at |
|---|---|---|
| `contracts/` | all | `contracts/README.md` (change only with team agreement) |
| `engine/` | WP1 rules | `engine/README.md` |
| `cantons/`, `sources/`, `api/`, `scripts/`, `assistant/` | WP2 canton layer + API + assistant backend | `cantons/README.md` |
| `reader/` | WP3 booklet reader | `reader/README.md` |
| `web/` | WP4 interface | `web/README.md` |
| `tests/golden/` | all | `tests/golden/README.md` |

The seams between packages: WP1 `engine.evaluate.evaluate_vaccine()` (medical +
OKP, never looks at the canton) and WP2 `cantons.lookup.permission()` meet only in
`api/service.py` (which also adds co-administration across vaccines). WP3 produces
`BookletRead` (birth date, sex, `list[HistoryEntry]`; `READER=mock|samples|local`). WP4 only calls `web/src/api/client.ts`; its types come from the
generated `web/src/api/openapi.ts` (`npm run gen:types`), never written by hand.

Engine rules: `schedule.type` picks a handler in `engine/evaluate.py` (`series`, `seasonal`,
`booster`, `multi`; see `engine/README.md`); hard stops, co-administration and the read-confidence
threshold (`engine/config.py: MIN_READ_CONFIDENCE`) each live in one place.

## Commands
```bash
source .venv/bin/activate          # setup: see README "Getting started"
make data                          # once: sources.json, cantons.json, Markdown, fixtures (needs poppler, pymupdf4llm)
pytest -q                          # must stay green before you hand work back
make check                         # pytest + web build, lint, i18n
(cd web && npm run build) && uvicorn api.main:app   # one process: UI at /, API under /api
uvicorn api.main:app --reload      # dev: API on :8000, with `cd web && npm run dev`
cd web && npm run dev:mock         # UI without API (engine answers recorded for the demo cases)
make fixtures                      # after a rule change: re-record the mock fixtures
python scripts/update_data.py --pdf D02=new.pdf --version D02="…"  # new data → data/staging + REPORT.md (also --table, --pack)
python scripts/update_data.py --promote   # after review (REVIEWED.txt) + tests; --rollback undoes it. Restart the API.
make types                         # after a contract change: regenerate web/src/api/openapi.ts
```

## Definition of done for any change
- `pytest -q` green (with data generated), and `npm run build && npm run lint` if you touched `web/`.
- A golden case in `tests/golden/` for every new rule or behaviour.
- Contracts unchanged, or changed together with every user of them (then `make types`).
- Rules changed → `make fixtures` (tests/test_fixtures.py fails until you do).
- `CLAUDE.md` and `AGENTS.md` stay identical (tests/test_docs.py).
- Don't commit or push unless your human asks.

## Specs
- Booklet upload / scan UI (WP4 step 5): `docs/guided-scan.md` (proposal, uses existing contracts).

## Reading the GSK data: use the Markdown, not the PDFs

- **Read `GSK Data/markdown/*.md`, never the PDFs in `GSK Data/`.** A PDF costs far more tokens to load than its Markdown version.
- **Start at `GSK Data/markdown/README.md`.** It maps each question (who should be vaccinated, what OKP pays, when a medical order is needed, RSV, canton permissions) to the one file that answers it. Open only that file.
- **`BAG_Schweizerischer_Impfplan_2026_DE.md` is about 230 KB.** Grep it or read it in ranges, and never load it whole.
- **Cite as file + page.** Use the `<!-- page N -->` marker above the passage. It matches the PDF page.
- **Open a PDF only to check one page:** a figure (figures are not in the Markdown), a garbled table, or a colour-coded cell.
- **Canton permissions:** `GSK Data/02_Cantonal_table.xlsx` is the primary source (frozen 2 Dec 2026). The pharmaSuisse Markdown table is a cross-check.
- **If you change a PDF, regenerate:** `make data` (Markdown, sources.json, cantons.json, fixtures).

## Case rules (from the GSK pack README)

- Use **5 December 2026** as "today" when working out what is due.
- **The official documents win.** If the code, the Markdown or a model's answer disagrees with them, follow the official document.
- **Every recommendation must cite its official source.**
- **No medical advice.** The tool supports the pharmacist, who makes the final decision.
- **Booklet entries:** if one can't be read with certainty, say so instead of guessing.
- **Keep the data pack internal.** Never upload it to public tools, repos or pages.
