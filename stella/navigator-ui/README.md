# Vaccine Navigator: interface (WP4)

The pharmacist interface: canton setup, booklet check, counter questions, result cards, "Show calculation" with sources, patient explainer and a calendar reminder, in German and French.

**Right now it runs on mock data** ([`src/engine/mock-engine.js`](src/engine/mock-engine.js)) for the three demo cases. The data format is defined in [`../CONTRACT.md`](../CONTRACT.md).

## Run it

It's plain JavaScript modules: there's no build step and nothing to install. Browsers block modules opened straight from disk, so serve the folder:

```bash
cd stella/navigator-ui
python -m http.server 8000
```

Then open <http://localhost:8000>.

| Link | What it does |
|---|---|
| `/` | Normal flow: pick the canton, then a demo case |
| `/?case=gsk` | Starts the GSK example directly (also `rochat`, `morand`) |
| `/?case=rochat&skip=1&lang=de` | Jumps to the result: confirms all entries, answers every question "no" |
| `/test.html` | Self-test: every case × every answer, contract fields, DE/FR templates. Must say **PASS**. |

## Files

| File | What it is |
|---|---|
| `src/app.js` | Screens and flow |
| `src/i18n.js` | All DE/FR text. The engine returns keys; only this file turns them into words. |
| `src/contract.js` | Shared ids: vaccines, cantons, source documents |
| `src/engine/mock-engine.js` | Mock `evaluate(request) → response` for the three demo cases |
| `src/ics.js` | Calendar file for the next dose, built on the device |
| `test.html` | Self-test |

## Connecting the real engine

1. The engine exports `evaluate(request)` returning the response format in `CONTRACT.md`.
2. In `src/app.js`, change the import from `./engine/mock-engine.js` to the real engine and set `USING_MOCK = false`.
3. Add a DE and an FR template to `src/i18n.js` for every new key, then run `test.html`.

## Privacy

Patient data lives only in memory. It's gone after **Clear session** or a page reload. Only the pharmacy's canton and language are saved in the browser. Nothing is sent over the network.

## Still to do

- [ ] Connect the real rules engine and the booklet reader (photo upload is in place but disabled)
- [ ] Patient screen: side effects from the official product information (marked `TODO source`)
- [ ] QR code for the reminder (bonus); the .ics download already works
- [ ] EN/IT templates (bonus)
- [ ] A screen for questions without a booklet (age and request entered by hand)
- [ ] Pitch deck and demo script
