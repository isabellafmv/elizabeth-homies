# reader/ — WP3: booklet reader

**Goal:** booklet photos → confirmed `list[HistoryEntry]` the engine can trust.
Images are processed in memory and dropped; never saved, never logged.

## Files
- `base.py` — `BookletReader` protocol: `read(images: list[bytes]) -> list[HistoryEntry]`.
- `adapters/mock.py` — returns `ground_truth/<booklet>.yaml` (default; lets WP2/WP4 work now).
- `adapters/hosted.py` — TODO: hosted vision model, zero data retention, demo on fictional booklets.
- `adapters/local.py` — TODO: wrap the local reader (`Dominik/booklet_reader/`, Ollama + qwen3-vl). What it returns and how to map it to `HistoryEntry`: `Dominik/booklet_reader/output.md`.
- `registry.py` — `READER=mock|hosted|local` env var picks the adapter used by `POST /read-booklet`.
- `normalize.py` — shared, deterministic: `parse_date`, product/page-heading lookups. Extend here.
- `products.yaml` — product → vaccine and page heading → vaccine maps.

## Order of work
1. Hand-transcribe all five booklets into `ground_truth/B1_Meier.yaml` … `B5_Morand.yaml`
   (images in `data/raw/GSK_Data_Pack/03_Vaccination_booklets/`). `B2_Rochat.yaml` is a partial start.
2. Add checks in `normalize.py`: page/content mismatch (Spikevax on the B2 influenza page),
   duplicate lot numbers (B1 FSME lot VR2Q41 twice), unreadable → `None` + low confidence.
3. Build `hosted.py`; measure field accuracy against ground truth for all five.
4. Fill `raw_text` and `confidence` so WP4's confirm screen can show what was seen.

Rules: never guess an unreadable field; confidence < 0.8 and not confirmed makes the
engine return `info_missing`. Brands are evidence only, never recommended.
