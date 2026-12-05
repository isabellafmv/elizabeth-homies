# WP3: Booklet reader — from a photo to a confirmed vaccination history

> **Draft proposal, written by WP4 from the data contract and the case brief.** If your work package text says something different, your text wins: change this file. **Owner:** _name_

## Goal

Turn photos of a paper vaccination booklet into a list of vaccinations the rules engine can use. Flag every entry that can't be read with certainty instead of guessing it. The pharmacist confirms or rejects each flagged entry in the interface.

The jury brings a booklet the team hasn't seen, so this has to work beyond B1–B5.

## Builds

- `readBooklet(photos) → HistoryEntry[]`, in the format of [`stella/CONTRACT.md`](stella/CONTRACT.md#historyentry-booklet-reader--interface--engine).
- **Brand mapping:** a table from product and brand names to the 8 vaccine ids. Booklets use brand names such as *Spikevax*, *Bexsero*, *Boostrix* and *Shingrix*, so each name needs a vaccine id. Anything outside the 8 becomes `"other"` (a bonus, not a requirement).
- **Date handling:** set `datePrecision` to `"year"` or `"month"` when the booklet only gives that much. Never invent a day.
- **Notes:** for each uncertain entry, add a `note` key that says why: illegible, copied without a stamp, written on the wrong page, and so on.

## The one rule that matters most

> **Never guess.** If an entry can't be read with certainty, mark it `uncertain` or `illegible`. Then the interface asks the pharmacist, who decides.

- `confidence`: `"certain"` only when vaccine, date and page are all clear.
- `confirmed` always starts as `null`. Only the pharmacist sets it.

## Test booklets

`GSK Data/03_Vaccination_booklets/` holds 5 fictional booklets, as photos of double pages:

| Booklet | Canton | Language | Notes |
|---|---|---|---|
| B1 Meier | ZH | German | 3 double pages |
| B2 Rochat | NE | French | Demo case 2. Expected: 7 entries, 2 of them uncertain (a dT booster from 1977 copied without a stamp; Spikevax written on the flu page) |
| B3 Zbinden | BE | German | 3 double pages |
| B4 Furrer | VS | German | 2 double pages |
| B5 Morand | VD | French | Demo case 3. Expected: 3 entries, all certain (Bexsero dose 1 on 12.09.2026) |

The worked-out B2 and B5 entries are in [`stella/navigator-ui/src/engine/mock-engine.js`](stella/navigator-ui/src/engine/mock-engine.js). Your output for those two should match them.

For B1, B3 and B4, write the expected entries by hand first. Then measure:
- **Correctly read:** how many certain entries were right.
- **Wrongly certain:** how many entries were marked certain but are wrong. This must be 0.
- **Flagged:** how many entries were flagged for the pharmacist.

These numbers go in the pitch.

## Privacy and the data pack

- **Fictional data:** the booklets are fictional, but the data pack is **internal: don't upload it to public tools**. Before sending booklet photos to any cloud AI or vision service, ask the GSK mentors whether that's allowed. If not, use a model that runs locally, or have the pharmacist type the entries in.
- **Patient photos:** photos taken in the app stay in memory only, like the rest of the session.

## Done when

- B2 and B5 produce the entries above, with the same flags.
- B1, B3 and B4 are checked against your hand-written list, with zero wrongly certain entries.
- An unseen booklet gives a usable list in under about 10 seconds. That leaves room for the 30-second target.

## Hand-off

The interface already has the booklet screen: upload, list, confirm or reject, undo. Photo upload is in place but disabled until your reader is connected. Export `readBooklet()` from a JavaScript module or a small local API, then tell WP4 so they can switch it on.

## Fallback for the demo

If the reader isn't reliable in time, the presenter types the jury's booklet entries into the confirm screen. Say so openly in the pitch.
