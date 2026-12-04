# Work packages

Who builds what in the Trusted Vaccine Navigator, where each package starts, and
where the packages meet. Details are in the README in each package's folder.
Read [`CLAUDE.md`](CLAUDE.md) first: its hard rules apply to every package.

| WP | What | Folders | Start at | Owner |
|---|---|---|---|---|
| WP1 | Medical and insurance rules: due or not, next date, OKP coverage | `engine/` | [`engine/README.md`](engine/README.md) | _name_ |
| WP2 | Canton layer and API: may this pharmacy vaccinate, source passages, `/evaluate` | `cantons/`, `sources/`, `api/`, `scripts/` | [`cantons/README.md`](cantons/README.md) | _name_ |
| WP3 | Booklet reader: photo of the vaccination booklet to a list of entries | `reader/` | [`reader/README.md`](reader/README.md) | _name_ |
| WP4 | Counter interface, patient explainer and pitch | `web/` | [`web/README.md`](web/README.md) | Stella |
| all | Shared data shapes and the golden test cases | `contracts/`, `tests/golden/` | [`contracts/README.md`](contracts/README.md), [`tests/golden/README.md`](tests/golden/README.md) | team |

## Where the packages meet

```
WP3 reader ──list[HistoryEntry]──┐
                                 ▼
WP4 web ──EvaluateRequest──▶ api/service.py ──EvaluateResponse──▶ WP4 web
                              │           │
          WP1 engine.evaluate.evaluate_vaccine()   WP2 cantons.lookup.permission()
          (medical + OKP, never the canton)        (this pharmacy's canton)
```

- WP1 and WP2 meet only in `api/service.py`.
- WP3 returns `list[HistoryEntry]` through `/read-booklet`.
- WP4 talks to the API only through `web/src/api/client.ts`.
- The shapes are in `contracts/models.py`. Change them only together with every package that uses them.

## WP1: medical and insurance rules

- **Builds:** one YAML file per vaccine in `engine/rules/`. Herpes zoster works end to end; next come influenza, COVID-19, dT(pa), TBE, pneumococcal, meningococcal and RSV.
- **Each rule:** conditions on patient facts, a status, a next date, OKP coverage, and a citation `{doc_id, page, quote}` with a verbatim quote.
- **Unknown facts:** go to `missing_facts`, and the interface asks them. Hard stops (pregnancy, immunodeficiency, no vaccination record) come first.
- **Done when:** every rule has a golden case, its reason ids are in `web/src/i18n/de.json` and `fr.json`, and `pytest -q` is green.

## WP2: canton layer and API

- **Builds:** for the pharmacy's canton, whether it may give each vaccine. The answer is `allowed`, `not_in_list`, `follow_up_only`, `below_min_age` or `uncertain`, with the citation.
- **Source:** `GSK Data/02_Cantonal_table.xlsx` (as of 2 Dec 2026) is primary; the pharmaSuisse table is a cross-check.
- **Also owns:** `sources/` (source text per page, quote check) and `api/` (`/evaluate`, `/read-booklet`).
- **Done when:** the WP2 rows in `tests/golden/README.md` are ticked off.

## WP3: booklet reader

- **Builds:** photos of a vaccination booklet into `list[HistoryEntry]`: vaccine, product, date, dose, confidence and the text as read.
- **Adapters:** `mock`, `hosted` and `local` in `reader/adapters/`; `READER=` picks one. Shared clean-up goes in `reader/normalize.py`.
- **Uncertain entries:** a field that can't be read with certainty stays `null` with low confidence. Below 0.8 the pharmacist confirms or rejects the entry.
- **Ground truth:** `reader/ground_truth/B1…B5.yaml`.
- **Open proposal from WP4:** also return the personal details from page 1, as `{person: {birth_date, sex, confidence, raw_text}, entries}`. The interface then fills in age and sex, and asks for them when the read is uncertain. See `web/src/lib/person.ts`. This needs team agreement.

## WP4: interface, patient explainer and pitch

- **Builds:** the counter flow in `web/`: canton setup, entry form, booklet check, one question at a time, result cards with traffic light and sources, and a patient explainer with calendar reminder.
- **Languages:** DE, FR, EN and IT, all text from templates.
- **Runs without the API:** `npm run dev:mock`, with three demo cases (GSK, Rochat NE, Morand VD).
- **Pitch:** demo script in [`stella/DEMO_SCRIPT.md`](stella/DEMO_SCRIPT.md).
- **Done when:** `npm run build && npm run lint` pass and the demo runs against the real API.

## Early drafts

The first drafts for WP1 to WP3, written before this layout existed, are in
[`stella/`](stella/): `WP1_RECOMMENDATIONS.md`, `WP2_PHARMACY_RULES.md` and
`WP3_BOOKLET_READER.md`. Where they disagree with the folder READMEs, the folder
READMEs win.
