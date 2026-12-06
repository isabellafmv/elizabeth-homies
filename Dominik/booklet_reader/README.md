# Booklet reader (WP3, local model): photo → table

Turns photos of one vaccination booklet into rows of *vaccine + date*, plus the patient's
date of birth, age and sex, **with an uncertainty score for every field**. Runs entirely on
the laptop: nothing leaves the device. No training or fine-tuning: an off-the-shelf vision
model plus explicit lookup tables and checks in code.

This is the working prototype for `reader/adapters/local.py` (see `reader/README.md`).
What goes to the front end is documented in `web/README.md` → *Booklet reader output*.

## Setup
- **Vision model: runs natively, not in Docker.** OrbStack/Docker on macOS has no GPU
  access, so a model in a container would be CPU-only and very slow.
  ```bash
  ollama pull qwen3-vl:8b-instruct   # use the instruct edition: the plain tag "thinks" and returns no JSON
  ```
- **Parallel model calls:** `extract.py` sends all calls for one booklet at once (up to
  `VLM_PARALLEL`, default 4). Ollama serves one at a time unless told otherwise, so set
  `launchctl setenv OLLAMA_NUM_PARALLEL 4` and restart the Ollama app. Each slot keeps its
  own 16k context (about 2.4 GB more memory per slot); lower it if the Mac runs short.
- **Everything else runs in OrbStack** and reaches Ollama at `host.docker.internal:11434`.
  ```bash
  docker compose build
  ```

## Commands
```bash
# Read one booklet (all its photos, personal-data page first) -> data/outputs/B4.json + B4.csv
docker compose run --rm tools python extract.py /data/booklets/B4_Furrer_p1-2.jpg /data/booklets/B4_Furrer_p3-4.jpg --id B4

# All five pack booklets + score against the reference answers (~5 min)
docker compose run --rm tools ./run_all.sh

# Results page: each photo next to what was read, coloured by score, compared with the reference
python3 tools/report.py && open data/outputs/report.html

# Check the hand-made reference answers (and see age per patient)
docker compose run --rm tools python tools/check_ground_truth.py

# Make photo-like variants of every booklet image (+ anything in data/raw_extra/)
docker compose run --rm tools python tools/augment.py --per-level 10

# Lookup only: text -> vaccine code
python3 -m lookup.lookup "DiTePer + Polio" "Boostrix Polio" "Dukor.. 2x"
```

## Pipeline
1. **Vision model** (`extract.py`, Ollama, temperature 0, fixed JSON format) transcribes each
   photo: section title, personal data, and per row the date *as written*, vaccine text,
   sticker or handwritten, lot, sticker EXP, dose note, stamp. Unreadable characters → `?`.
2. **Token probabilities** from the model give `p_model` per field: the probability of the
   least certain token in that value, plus the runner-up readings.
   **Photo order:** pass the photos in upload order, the personal-data spread first (see
   `docs/guided-scan.md`; the rest in any order). Page numbers come from that order, never
   from file names. A photo shows two pages (open booklet), one (a cover with the personal
   data) or three (a fold-out, e.g. the older Swiss booklet `J1`); pages are counted left to
   right across the photos: photo 1 = pages 1–2, photo 2 = pages 3–4 for ordinary booklets,
   a cover then a fold-out = page 1, pages 2–4. Each row records its `photo` index, so the
   confirm screen can show the right photo next to it.
   **Crop:** a booklet lying on a clearly darker background is cropped to the booklet (plus a
   3 % margin) before the model sees it, only when that removes at least 30 % of the photo
   (`booklet_box`): fewer image tokens, so faster. The pack photos B1–B5 and the extra photos
   are passed on unchanged; J1 loses about 40-50 % of its pixels.
   **Fold-outs:** a booklet whose outline shows three portrait pages side by side is cut at the
   folds (`split_pages`) and each page is read on its own, enlarged; a lone portrait page is
   read as exactly one page. Two-page spreads stay whole. On J1: 14/14 rows on the right page
   (whole photo: 8/14).
   **Unreadable, per field:** the model lists the fields holding a `?` (`unreadable`); only
   those go to review (an unreadable lot no longer blocks a clean date and vaccine).
   **Measure a change:** `python tools/bench.py J1 B1 B2 B3 B4 B5 X1 X2 X3 X4 X5 X6 --tag NAME`
   (native Ollama), then `python evaluate.py --run NAME B1 ...` and `python tools/review_reasons.py
   runs/NAME B1 ...` to see which check sends what to review.
   **Not vaccinations:** tuberculin skin tests (Moro, Mantoux; they share the BCG page in older
   booklets) are left out, by the prompt and again in code (`is_tuberculin_test`).
3. **Code, not the model**, does the rest: date parsing (two-digit years via date of birth,
   `?` → lower precision, never filled in), vaccine lookup, age, canton hint, flags, checks.

## Uncertainty per field
Every read field has a `confidence` object (`schema.FieldConfidence`):

| Key | Meaning |
|---|---|
| `p_model` | Vision model's probability for the weakest token of the value (1.0 = no doubt) |
| `weakest`, `alternatives` | That token and what else the model considered, e.g. `"2"` vs `"7"` |
| `p_check` | Checks in code: date valid and between birth and 05.12.2026, not after the sticker's expiry, vaccine found in lookup (exact 1.0, shorthand 0.95, partial shorthand 0.6, fuzzy ≤0.9), century unambiguous |
| `score` | `p_model × p_check` |
| `needs_review` | `score < 0.90` (`schema.REVIEW_BELOW`, to calibrate), or a blocking note: only month/year known, fuzzy/no lookup match, illegible, patient-reported, copied entry, section mismatch |
| `notes` | Plain reasons, e.g. `"date after sticker expiry 05.2004: date or expiry misread?"` |

Fields with a score. **Patient:** `last_name`, `first_name`, `date_of_birth`, `sex`, `postcode_city`, `allergies`.
**Row:** `date`, `vaccine`, `source`, `lot`, `expiry`, `dose_note`, `stamp`.

## Output columns
`data/outputs/<id>.json` = `schema.Booklet`: `booklet_id`, `language`, `patient`, `entries[]`.

**`patient`:** `last_name`, `first_name`, `date_of_birth_raw`, `date_of_birth`, `age_years`
(computed for 05.12.2026), `sex` (`f|m|unknown`), `postcode`, `city`, `canton` (hint from
address), `allergies_raw`, `confidence{field → FieldConfidence}`.

**`entries[]`** (also flattened into `data/outputs/<id>.csv`):

| Column | Example | Notes |
|---|---|---|
| `photo`, `page`, `row` | 0, 2, 4 | Upload order (0-based); pages counted left to right across the photos (see Pipeline); row from the top |
| `section` | `dtp_polio` | Page heading: `dtp_polio, mmr, tbe, influenza, other` |
| `date_raw` | `5.11.93` | Exactly as written |
| `date_iso` | `1993-11-05` | First of month/year when less precise |
| `date_precision` | `day` | `day, month, year, unreadable` |
| `source` | `sticker` | `sticker, handwritten, both` |
| `vaccine_raw` | `DiTePer + Polio` | As written / printed |
| `product` | `Boostrix` | Brand if identifiable |
| `vaccine_code` | `DTP-IPV` | `lookup/vaccine_codes.csv`: antigens, which of the 8 case vaccines, live yes/no |
| `lot`, `expiry_raw` | `AC37B514BA`, `11.2018` | Expiry is the sticker's EXP, **not** the vaccination date |
| `dose_note` | `1/2` | Dose numbering / remark |
| `stamp` | `stamp` | `stamp, signature_only, none` |
| `flags` | `year_only;no_stamp` | `illegible, year_only, patient_reported, copied_entry, no_stamp, section_mismatch, dose_number_noted, unknown_product` |
| `confidence` | JSON | Per field, see above. CSV has `date_score`, `date_alternatives`, `vaccine_score`, `lot_score`, `needs_review`, `notes` |

Mapping to the team contract (`contracts.models.HistoryEntry`): `vaccine` = case vaccine of
`vaccine_code` (`dtp_booster`→`dtp`, others by name, `other`→`null`); `product`; `date` =
`date_iso` only if precision is `day`; `dose_no` from `dose_note`; `confidence` = min of the
date and vaccine scores; `raw_text` = `"<date_raw> | <vaccine_raw>"`.

## Lookup table
- `lookup/vaccine_codes.csv`: 50 codes → antigens, case vaccine, live vaccine yes/no.
- `lookup/products.csv`: ~125 brand and generic names (DE/FR/IT) → code.
- `lookup/lookup.py`: exact name → DTP shorthand parser (`DiTePer`, `DTPa-IPV`, `dT`, `Td`, …)
  → fuzzy brand match (always flagged). On the 68 reference rows: **66/68 exact**; the two
  others are deliberate (Mencevax = older polysaccharide ACWY, now corrected in the
  reference; the blurred "Dukor…" → *Dukoral?*, flagged for review).

## Current results (`run_all.sh`, qwen3-vl:8b-instruct, ~30 s per photo)
| Field | Correct | Wrong values caught by `needs_review` | Correct values sent to review |
|---|---|---|---|
| vaccine | 56/66 | 10/10 | 14/56 |
| date | 60/66 | 5/6 | 14/60 |
| patient fields | weak | see below | |

Known problems, next to fix:
- **Personal-data page:** the model often returns no patient block (B1, B2, B5), and in B5 it
  read the address lines as vaccination rows. Fix: separate prompt for the personal-data page.
- **Blurred day guessed with high confidence** (B4 "?.06.2013" read as "2.06.2013", p=0.98):
  token probabilities don't catch a confident guess on a blurred patch. Fix: crop each row
  and add a sharpness check, or ask the model a second, narrow question about that cell.
- **"Polio" read as "Potio"** on B1, so the lookup misses polio. It is flagged, but should be
  read correctly: per-row crops at higher resolution.
- Too many false alarms (~23%) for the 30-second target: calibrate `REVIEW_BELOW` on
  `data/augmented/`.

## Files
| Path | What |
|---|---|
| `extract.py` | Photos → `Booklet` JSON + CSV with per-field uncertainty |
| `evaluate.py`, `run_all.sh` | Score against `ground_truth/`: accuracy, wrong values caught, false alarms |
| `schema.py` | Output format, flags, `FieldConfidence`, reference date 5.12.2026 |
| `lookup/` | Vaccine codes, product names, matcher |
| `ground_truth/patients.csv`, `entries.csv` | Reference answers B1–B5 (68 rows). **Hand-transcribed from the photos: check lot numbers against the image** |
| `tools/augment.py` | Variants: tilt, perspective, shadow, glare, blur, noise, low resolution, JPEG. `mild`/`medium`/`hard`, seeded |
| `tools/check_ground_truth.py` | Validates the reference answers |
| `smoke_test.py` | One photo through the model, raw JSON |
| `data/` | Outputs, variants, extra photos. **Not committed** |

## Rules for the data
- Only **fictional** booklets (the pack rule). No real people's booklets, including our own,
  unless every personal field is covered before the photo is taken.
- When you add photos, also add their rows to `ground_truth/`, otherwise they can't be scored.
