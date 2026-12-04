# Vaccine Navigator: interface (WP4)

The pharmacist interface: canton setup, booklet check, counter questions, result cards, "Show calculation" with sources, patient explainer and a calendar reminder, in German and French (required) plus English and Italian (bonus).

**Right now it runs on mock data** ([`src/engine/mock-engine.js`](src/engine/mock-engine.js)). The three demo cases are fully worked out. For a typed-in case, the mock only checks what can be looked up directly: whether the canton allows the vaccine in pharmacies (and from what age), and the national hard stops (under 16, pregnancy, immunodeficiency, unknown vaccination status). Recommendation and insurance coverage show as "not computed yet" until the real engine is connected. The data format is defined in [`../CONTRACT.md`](../CONTRACT.md).

## Run it

It's plain JavaScript modules: there's no build step and nothing to install. Browsers block modules opened straight from disk, so serve the folder:

```bash
cd stella/navigator-ui
python -m http.server 8000
```

Then open <http://localhost:8000>.

| Link | What it does |
|---|---|
| `/` | Normal flow: pick the canton, then **New consultation** (typed in) or a demo case |
| `/?case=manual&canton=NE&age=62&want=herpes_zoster,rsv` | Entry screen, pre-filled (add `&skip=1` to jump to the result) |
| `/?case=gsk` | Starts the GSK example directly (also `rochat`, `morand`) |
| `/?case=rochat&skip=1&lang=de` | Jumps to the result: confirms all entries, answers every question "no" |
| `/test.html` | Self-test: every case × every answer, contract fields, DE/FR templates. Must say **PASS**. |
| `/ui-test.html` | Click-through test: runs the demo flows in a frame, including changing answers. Must say **PASS**. |

## Files

| File | What it is |
|---|---|
| `src/app.js` | Screens and flow |
| `src/i18n.js` | All DE/FR text, plus the language switch. The engine returns keys; only the language files turn them into words. |
| `src/lang/en.js`, `src/lang/it.js` | English and Italian text: same keys as DE/FR |
| `src/contract.js` | Shared ids: vaccines, cantons, source documents |
| `src/engine/mock-engine.js` | Mock `evaluate(request) → response`: the three demo cases, plus typed-in cases (canton permission and national hard stops only) |
| `src/engine/canton-rules.js` | Generated from the canton Excel by `../scripts/export_cantonal_rules.py`. Don't edit by hand. |
| `src/ics.js` | Calendar file for the next dose, built on the device |
| `test.html` | Self-test of the engine responses and templates |
| `ui-test.html` | Click-through test of the screens |

## Connecting the real engine

1. The engine exports `evaluate(request)` returning the response format in `CONTRACT.md`.
2. In `src/app.js`, change the import from `./engine/mock-engine.js` to the real engine and set `USING_MOCK = false`.
3. Add a template for every new key in all four languages (`src/i18n.js` for DE/FR, `src/lang/` for EN/IT), then run `test.html`.

## Privacy

Patient data lives only in memory. It's gone after **Clear session** or a page reload. Only the pharmacy's canton and language are saved in the browser. Nothing is sent over the network.

## Still to do

- [ ] Connect the real rules engine and the booklet reader (photo upload is in place but disabled)
- [ ] Patient screen: side effects from the official product information (marked `TODO source`)
- [ ] QR code for the reminder (bonus); the .ics download already works
- [x] Demo script ([`../DEMO_SCRIPT.md`](../DEMO_SCRIPT.md)) and pitch deck (draft)
- [x] English and Italian (bonus)
