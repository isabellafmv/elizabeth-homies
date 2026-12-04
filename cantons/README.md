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

## To do (in this order)
1. Conflict resolver: precedence official document > cantonal text > pharmaSuisse; show both sources when they disagree (NE pneumococcal, meningococcal, shingles age).
2. Confidence flags: GL (2020 text), AI + JU (pharmaSuisse only), GE (pre-2027 prescription text), NE → `low_confidence` + "check with the cantonal pharmacist".
3. GR "follow-up doses only": uses `facts.history` (typed history until WP3 lands). Already sketched in `lookup.py`.
4. Golden cases for the WP2 rows in `tests/golden/README.md` (ZH vs NE pneumococcal is the demo moment).
5. Privacy/CyberSeal-ready notes: no persistence, no patient data in logs, Swiss hosting plan.

Rules: no patient data in logs or files; don't add a database; the API stays stateless.
