# cantons/ + sources/ + api/ + scripts/ — WP2: canton layer, sources, API

**Goal:** answer "may this pharmacy (its canton) give it here?", back every claim
with an exact source, merge WP1 + WP2 into `VaccineAnswer`, and keep the test runner green.

## Files
- `scripts/build_cantons.py` → `data/generated/cantons.json` (208 rows keyed `CANTON|Vaccine name` + `national_2027`).
- `scripts/extract_sources.py` → `data/generated/sources.json` (PDF text per page, needs poppler `pdftotext`).
- `cantons/lookup.py` — `permission(canton, vaccine, facts) -> CantonResult`.
- `sources/store.py` — `enrich()` adds title/version/url to citations; `quote_found()` backs `test_quotes.py`.
- `api/service.py` — merges engine + canton, sets `may_vaccinate_here`, dedups citations, orders `next_questions`.
- `api/main.py` — stateless FastAPI: `GET /health`, `POST /evaluate`, `POST /read-booklet`.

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
   (readable, confidence ≥ 0.8 or confirmed) → `allowed`; an unclear entry → `uncertain`; none → `follow_up_only`
   (first dose by a doctor), and `has_record` is asked if unknown.
5. **Minimum age**: below it → `below_min_age`; age unknown → `age` goes to `missing_facts`.

`api/service.py` merges the verdict into the `VaccineAnswer`: reasons, citations (deduplicated), missing
facts, `rule_ids`. `may_vaccinate_here` needs a due status, `allowed`, and no open question.
Low confidence does not block "yes"; it adds the "check with the cantonal pharmacist" reason.

Citations from the table use `doc_id: T01`, no page; `sources.store.quote_found` checks that the quote sits
inside one table cell. `tests/test_cantons.py` checks every citation of all 208 rows.

Privacy: `api/PRIVACY.md` (no persistence, no patient data in logs, `Cache-Control: no-store`, Swiss hosting plan).

After changing `scripts/build_cantons.py`, rebuild: `python scripts/build_cantons.py data/raw/GSK_Data_Pack`.

Rules: no patient data in logs or files; don't add a database; the API stays stateless.
