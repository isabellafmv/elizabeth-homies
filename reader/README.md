# reader/ — WP3: booklet reader

**Goal:** booklet photos → birth date, sex and `list[HistoryEntry]` the engine can trust once
the pharmacist confirmed what the reader doubts. Images are processed in memory and dropped;
never saved, never logged.

## Flow
`POST /api/read-booklet` (photos in upload order, personal-data spread first)
→ `registry.get_reader().read(images)` → `contracts.models.BookletRead {person, entries}`
→ confirm screen (`web/src/components/FlowScreens.tsx`: flagged / low-confidence rows wait for
"Correct" or "Reject"; a certain birth date and sex pre-fill the form)
→ `POST /api/evaluate` (`engine/facts.py: usable` counts a row only if dated and either certain
or confirmed) → questions → result.

## Files
- `base.py` — `BookletReader` protocol: `read(images: list[bytes]) -> BookletRead`. Raises on failure (the API answers 502 `read_failed`, the UI asks to enter by hand).
- `booklet_map.py` — the local reader's `schema.Booklet` → contract, exactly as `Dominik/booklet_reader/output.md` §3. Pure, no model.
- `adapters/local.py` — **live**: Dominik's reader (`Dominik/booklet_reader/`, Ollama + `qwen3-vl:8b-instruct`), then `booklet_map`.
- `adapters/samples.py` — that reader's recorded outputs (`Dominik/booklet_reader/samples/outputs/`, fictional booklets), mapped the same way. The real reader's output, uncertainty included, without Ollama.
- `adapters/mock.py` — hand transcription in `ground_truth/` (default; tests).
- `adapters/hosted.py` — TODO: hosted vision model, zero data retention.
- `registry.py` — `READER` env var picks the adapter.
- `normalize.py`, `products.yaml` — shared date / product lookups (used by the mock and future adapters).

## Choosing the reader
| `READER` | What it does | Needs |
|---|---|---|
| `mock` (default) | Returns `ground_truth/$READER_MOCK_BOOKLET.yaml` | nothing |
| `samples` | Returns the recorded read of `$READER_SAMPLE` (`B1`–`B5`, `X1`–`X7`; default `B2`), whatever photo is uploaded | nothing |
| `local` | Reads the uploaded photos / PDF with the local vision model | `pip install -e '.[reader-local]'`, Ollama with `qwen3-vl:8b-instruct` (`Dominik/booklet_reader/README.md` → Setup). `OLLAMA_URL` defaults to `http://localhost:11434` |

```bash
READER=samples READER_SAMPLE=B2 uvicorn api.main:app     # demo the confirm screen with real reader output
READER=local uvicorn api.main:app                        # live: about 20-60 s per photo
```

## Mapping (booklet_map.py)
- `vaccine` from `vaccine_code` via `lookup/vaccine_codes.csv` (`dtp_booster` → `dtp`). Known vaccines
  outside the eight (MMR, hepatitis, HPV …) are dropped; unidentified rows (`vaccine_code = null`) stay
  with `vaccine = null`.
- `date` only when read to the day; `confidence` = lowest of the date and vaccine scores.
- `flags`: the reader's blocking flags (`section_mismatch` → `wrong_page`) plus `review_date` /
  `review_vaccine` for the field that needs review, so the pharmacist knows what to check. Info flags (`no_stamp`, `dose_number_noted`) are not passed on: every
  flag blocks a row until confirmed.
- `person`: birth date (to the day), sex, the lower of their scores, `needs_review` if either is doubted.
  Never name, address, allergies or the address canton (the pharmacy's canton counts).

Rules: never guess an unreadable field; a flagged or low-confidence row (< `MIN_READ_CONFIDENCE`) that is
not confirmed makes the engine return `info_missing`. Brands are evidence only, never recommended.
Tests: `tests/test_reader.py` (mapping on every recorded sample), golden `tests/golden/b2_reader_*.yaml`.
