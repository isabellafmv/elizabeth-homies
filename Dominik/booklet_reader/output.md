# Booklet reader output (for the adapter `reader/adapters/local.py`)

What the local booklet reader returns, and how to turn it into the team contract
(`contracts.models.HistoryEntry`) for `POST /read-booklet`. The reader is in this folder;
the adapter is yours to write. Questions: Dominik (WP3).

## 0. Already digitised: test the interface now, without the model

The booklets have already been read. The reader's outputs are in
[`samples/outputs/`](samples/outputs/), in exactly the format described below (section 2).
You can build and test the confirm screen and the uncertainty display (per-field `score`,
`needs_review`, `alternatives`, `date_other_readings`, `flags`) without Ollama or a
GPU. For example, a mock adapter can load `samples/outputs/B2.json` and apply the mapping in
section 3.

| Files | Booklets | Reference answers (what is really written) |
|---|---|---|
| `B1`–`B5` | The five pack booklets (fictional patients) | `ground_truth/entries.csv`, `patients.csv` |
| `X1`–`X6` | Photos from the web (`X1` synthetic, ticked-column layout) | same files |
| `S01`–`S20` | 20 synthetic booklets from the team (`GSK Data/04_additional_booklets/synthetic_vaccination_booklets_20/`) | that folder's `booklet_XX.json` |
| `S21`–`S27` | 7 synthetic yellow booklets (`…/synthetic_yellow_vaccination_booklets_7/`): crossed-out dates (`S22`, `S26`: flag `corrected`), tables across both pages, brand and disease in separate columns | that folder's `booklet_XX.json` |

`B1`, `B3`–`B5`, `X1`–`X6`, `S01` and `S21`–`S27` come from the current reader (with `brand_raw`,
`crossed_out` and the `corrected` flag); `B2` and `S02`–`S20` from the run before (without those fields).

`<id>.csv` is the same data, flat, for a spreadsheet. Each file is one run of the model;
a new run can give slightly different values. To see each photo next to what was read,
coloured by score: `python3 tools/report.py` (local only, it embeds the photos).

## 1. Call it

```python
import sys; sys.path.insert(0, "Dominik/booklet_reader")   # its modules are top level: extract, schema, dates, lookup
from extract import extract

booklet = extract(images, "upload")   # images: list[bytes], upload order -> schema.Booklet (pydantic)
```

- **`images`**: the uploaded files' bytes, in upload order, **personal-data spread first**
  (`docs/guided-scan.md`). JPEG, PNG, or PDF; each PDF page counts as one photo. File paths
  also work (CLI).
- **Nothing is written or logged.** Photos stay in memory. Progress lines on stdout carry
  only `photo1`, sizes and timings, never patient values. Don't call `main()`: that is the CLI,
  and it writes JSON/CSV files and prints the name.
- **Needs** Ollama running natively with `qwen3-vl:8b-instruct`, plus `httpx`,
  `opencv-python-headless`, `numpy`, `pymupdf`, `pydantic` (`requirements.txt`).
- **Environment:**

  | Variable | Default | When the API runs natively |
  |---|---|---|
  | `OLLAMA_URL` | `http://host.docker.internal:11434` (Docker) | `http://localhost:11434` |
  | `VLM_MODEL` | `qwen3-vl:8b-instruct` | |
  | `VLM_PARALLEL` | `4` model calls at once | Only faster if Ollama runs with `OLLAMA_NUM_PARALLEL` ≥ 2 |

- **Slow:** up to 3 model calls per photo (personal data until found, full read, date check),
  **about 20–60 s per photo** on an M-series Mac. The request is synchronous, so show a
  progress state and use a generous timeout (≥ 3 min for 3 photos).
- Errors: an exception (Ollama down, unreadable file) means no rows. Show "read failed,
  enter by hand"; never show a partial result as complete.

## 2. What comes back: `schema.Booklet`

```text
Booklet
├─ booklet_id   "upload"
├─ language     "de" | "fr"                (printed page language)
├─ patient      Patient
└─ entries[]    Entry, sorted by page, row
```

### `patient`

| Field | Type | Notes |
|---|---|---|
| `date_of_birth` | date \| null | Only set when the full day was read, and only from the personal-data page: a name or "DOB:" sticker on a vaccination page is ignored (`null`, the pharmacist types the age). `date_of_birth_raw` = as written |
| `age_years` | int \| null | Completed years on 05.12.2026, computed |
| `sex` | `f` \| `m` \| `unknown` | |
| `last_name`, `first_name`, `postcode`, `city`, `allergies_raw` | string \| null | **Do not pass on** (data minimisation): the engine needs only age and sex |
| `canton` | 2 letters \| null | Hint from the address. **Not used:** the pharmacy's canton counts |
| `confidence` | `{field: FieldConfidence}` | Keys: `date_of_birth`, `sex`, `last_name`, `first_name`, `postcode_city`, `allergies` |

### `entries[]` (one per vaccination row)

| Field | Type | Example | Notes |
|---|---|---|---|
| `photo` | int | `0` | Upload order, 0-based. Use it to show the right photo next to the row |
| `page`, `row` | int | `2`, `4` | Pages counted left to right across the photos in upload order (an open booklet = 2 pages, a cover = 1, a fold-out = 3): photo 0 = pages 1-2, photo 1 = pages 3-4 for ordinary booklets; row from the top |
| `section` | `dtp_polio\|mmr\|tbe\|influenza\|other` | `dtp_polio` | Printed page heading |
| `date_raw` | string \| null | `"5.11.93"` | Exactly as written |
| `date_iso` | date \| null | `1993-11-05` | First of month/year when less precise |
| `date_precision` | `day\|month\|year\|unreadable` | `day` | |
| `date_other_readings` | list[string] | `["01.09.1977 (no dots written)"]` | Other ways to read it; show as one-tap choices |
| `source` | `sticker\|handwritten\|both\|unknown` | `sticker` | `unknown` = placeholder row (`possibly_skipped`) |
| `vaccine_raw` | string \| null | `"Pneumococcal Prevenar 13"` | As written / printed: the vaccine cell, plus the brand if it was read separately |
| `brand_raw` | string \| null | `"Prevenar 13"` | Product name from the sticker or brand column, read separately from the "vaccination against" cell. Lookup sees both |
| `crossed_out` | string \| null | `"06.05.2023"` | Old, struck-through date of a corrected Date cell (flag `corrected`, seen by the second date reading). Then `date_raw` is the whole cell (`"06.05.2023 08.05.2023"`), `date_other_readings` lists `"06.05.2023 (crossed out)"` and `"08.05.2023 (new date)"`, and if the row held the old date its `date_iso` is `null`: the pharmacist picks |
| `product` | string \| null | `"Boostrix"` | Brand if identified. Evidence only, never recommend it |
| `vaccine_code` | string \| null | `"dTpa"` | Exact type, from `lookup/vaccine_codes.csv` (50 codes). `null` = not identified |
| `lot`, `expiry_raw` | string \| null | `"AC37B509AM"`, `"11-2025"` | Expiry is the sticker's EXP, **not** the vaccination date |
| `dose_note` | string \| null | `"1/2"`, `"booster"` | |
| `stamp` | `stamp\|signature_only\|none` \| null | | |
| `flags` | list | `["illegible"]` | See below |
| `confidence` | `{field: FieldConfidence}` | | Keys: `date`, `vaccine`, `source`, `lot`, `expiry`, `dose_note`, `stamp` |

### `FieldConfidence` (per field)

| Field | Meaning |
|---|---|
| `score` | 0–1, `p_model × p_check`. Use this one |
| `needs_review` | `true` = the pharmacist must look at this field (score < 0.90, or a blocking note). Exception: a field whose only note is its agreeing check (date: `second reading agrees`, vaccine: `lookup: exact`), no review flag on the row and a score from 0.60: no review, score `1 - (1 - s)²` (0.60 → 0.84), note `model unsure (s), every check agrees: no review` (`extract.trust_agreeing_checks`) |
| `notes` | Plain-English reasons, e.g. `"second reading '02.07.2021' = 02.07.2021: the readings disagree"`. For logs/debugging, **not for display**: the UI shows template ids only |
| `alternatives` | `[{text, p}]`: what else the model read for the weakest character |
| `p_model`, `weakest`, `p_check` | Ingredients of `score` |

### `flags`

| Flag | Meaning | Block until confirmed? |
|---|---|---|
| `illegible` | Part of the row could not be read | yes |
| `possibly_skipped` | Placeholder: a dated row seen by the second reading but not transcribed. Vaccine empty, score 0 | yes |
| `implausible_date` | Date doesn't fit birth date or vaccine launch: misread? | yes |
| `unknown_product` | Vaccine text not found in the lookup | yes |
| `section_mismatch` | Vaccine on another vaccine's page (COVID on the flu page) | yes (contract name: `wrong_page`) |
| `patient_reported` | "lt. Pat." / "selon patient": not documented | yes |
| `copied_entry` | "recopié" / "übertragen" | yes |
| `year_only` | Only a year written (`date_iso` = 1 Jan, precision `year`) | yes (date is `null` anyway) |
| `corrected` | The Date cell holds a struck-through date and a new one (`crossed_out`): which counts? | yes (date and vaccine are always `needs_review`, so the adapter passes on `review_date` and `review_vaccine`) |
| `no_stamp` | No stamp, signature only | no, show as info |
| `dose_number_noted` | "1/2", "2." written: series may be incomplete | no, show as info |

## 3. Mapping to `HistoryEntry` (the adapter's job)

| `HistoryEntry` | From the reader |
|---|---|
| `vaccine` | Look up `vaccine_code` in `lookup/vaccine_codes.csv`, column `case_vaccine`: `dtp_booster` → `"dtp"`; `influenza`, `covid19`, `tbe`, `herpes_zoster`, `pneumococcal`, `meningococcal`, `rsv` → same; `other` → see below; code `null` → `null` |
| `product` | `product` |
| `date` | `date_iso` **only if** `date_precision == "day"`, else `null` |
| `dose_no` | First number in `dose_note` (`"1/2"` → 1, `"2."` → 2, `"1re dose"` → 1); else `null` |
| `origin` | `"booklet"` |
| `confidence` | `min(confidence.date.score, confidence.vaccine.score)` (missing → 0) |
| `confirmed` | `false` (the confirm screen sets it) |
| `raw_text` | `f"{date_raw} \| {vaccine_raw}"`, e.g. `"5.11.93 \| DiTePer + Polio"`. With `crossed_out`, the struck value comes first, struck through with U+0336 (no words in any language): `"0̶6̶.̶0̶5̶.̶2̶0̶2̶3̶ 08.05.2023 \| Hepatitis A"` (the old date struck through inside the cell text) |
| `vaccine_code` | `vaccine_code` as is. The engine's pneumococcal rule uses `PCV13`, `PCV15`, `PCV20`, `PCV21`, `PPV23` (other types, e.g. `PCV7`, `PCV10`, `PCV`, make it ask). Meningococcal: `MenACWY`, `MenB` pick the series; `Men` (type not stated) makes it ask |
| `flags` | The blocking flags above (`section_mismatch` → `"wrong_page"`), **plus `"review_date"`** if `confidence.date.needs_review` and **`"review_vaccine"`** if `confidence.vaccine.needs_review` (the field to check; the person keeps `"needs_review"`) |

Why the review flags: a field can score 0.85 and still need review, for example
when two readings of the date disagree. With confidence ≥ 0.8 alone the engine would count
that dose. A flag makes both the engine (`engine/facts.py: usable`) and the confirm screen
wait for the pharmacist, and its name tells the pharmacist which field to check.

**Rows with a known vaccine outside the 8** (`case_vaccine == "other"`: MMR, hepatitis,
HPV, yellow fever …): no answer depends on them, and with `vaccine = null` the confirm screen
would ask about each one. Drop them, or show them greyed out without asking. Keep rows whose
`vaccine_code` is `null`: they might be one of the 8.

**Patient:** `/read-booklet` returns a bare list today. The web already accepts the
proposed shape `{person, entries}` (`web/src/lib/person.ts`); changing the endpoint is a
contract change, so agree first. When agreed:
`person = {birth_date: patient.date_of_birth, sex: "f"|"m"|null, confidence: min(dob score, sex score), raw_text: patient.date_of_birth_raw}`.
Only birth date and sex: no name, no address.

## 4. Example (fictional, shortened)

```json
{
  "booklet_id": "upload", "language": "fr",
  "patient": {"date_of_birth": "1959-08-02", "age_years": 67, "sex": "m", "canton": "NE",
              "confidence": {"date_of_birth": {"score": 0.99, "needs_review": false}}},
  "entries": [
    {"photo": 0, "page": 2, "row": 1, "section": "dtp_polio",
     "date_raw": "1977", "date_iso": "1977-01-01", "date_precision": "year",
     "date_other_readings": ["01.09.1977 (no dots written)"],
     "source": "handwritten", "vaccine_raw": "rappel Tétanos (recopié)", "product": null,
     "vaccine_code": "T", "flags": ["copied_entry", "no_stamp", "year_only"],
     "confidence": {"date":    {"score": 0.8, "needs_review": true, "notes": ["only year known"]},
                    "vaccine": {"score": 1.0, "needs_review": true}}},
    {"photo": 1, "page": 3, "row": 2, "section": "influenza",
     "date_raw": "21.10.2024", "date_iso": "2024-10-21", "date_precision": "day",
     "source": "sticker", "vaccine_raw": "Vaxigrip Tetra", "product": "Vaxigrip Tetra",
     "vaccine_code": "Influenza", "lot": "X1234", "flags": [],
     "confidence": {"date":    {"score": 0.99, "needs_review": false, "notes": ["second reading agrees"]},
                    "vaccine": {"score": 1.0,  "needs_review": false}}}
  ]
}
```

→ as `HistoryEntry`:

```json
[
  {"vaccine": "dtp", "product": null, "date": null, "dose_no": null, "origin": "booklet",
   "confidence": 0.8, "confirmed": false, "raw_text": "1977 | rappel Tétanos (recopié)",
   "vaccine_code": "T", "flags": ["copied_entry", "year_only", "needs_review"]},
  {"vaccine": "influenza", "product": "Vaxigrip Tetra", "date": "2024-10-21", "dose_no": null,
   "origin": "booklet", "confidence": 0.99, "confirmed": false,
   "raw_text": "21.10.2024 | Vaxigrip Tetra", "vaccine_code": "Influenza", "flags": []}
]
```

## 5. Limits to design for

- **Wrong values do happen, and a few without `needs_review`.** In a full run on the five
  pack booklets all wrong values were flagged, but results vary between runs: a blurred day
  in B4 has come through confidently before. On small web photos a misread month was not
  flagged until the low-resolution rule (< 1000 px) was added. Let the pharmacist correct
  any row, not only flagged ones. Current numbers: `README.md` → *Current results*.
- **Many rows go to review** (about 1 in 4 correct rows). Make confirming one tap.
- Rows can be **missing** (the model skipped them) and **placeholders** can appear
  (`possibly_skipped`). Show the photo next to the list so the pharmacist can compare.
- **Same input, slightly different output** between runs: don't cache or compare results by value.
