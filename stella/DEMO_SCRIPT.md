# Demo script: Trusted Vaccine Navigator

**For:** whoever presents the live demo, and whoever rehearses with them. **Owner:** Stella (WP4).
**Length:** about 5 minutes for the three cases and the assistant, plus time for the jury's live test.
**Target:** each case answered in **under 30 seconds**.

**Updated 05.12.2026** against the real engine (`uvicorn`, rules `2026-12-05.wp1-men-product-names`), not mock mode.
- Every result, reason and "what if" below was checked against the engine.
- The result pages were checked on screenshots.
- The click order before the result follows the booklet-first flow (Impfausweis → Fragen → Angaben → Ergebnis). It was not clicked through end to end: **rehearse it once** and correct the labels here if they differ.

---

## Before the demo (10 minutes before)

- [ ] Build and start with the real engine (one process):
  `cd web && npm run build && cd .. && uvicorn api.main:app` → <http://localhost:8000/>
  - The assistant needs `.env` with the model key. Without it, the assistant shows the matching passages only, which is still a valid demo.
- [ ] Checks: `pytest -q`, then `cd web && npm run build && npm run lint && npm run check:i18n`. All must pass.
- [ ] Rehearsal links: `/?case=gsk`, `/?case=rochat`, `/?case=morand` start a case.
  - Add `&skip=1` to jump to the result (all questions answered "no").
  - `&sheet=1&sheetlangs=de,fr` opens the patient sheet in two languages.
- [ ] Browser zoom at 125–150 %, full screen.
- [ ] Click **Sitzung löschen / Effacer la session**, so that no earlier case is showing.
- [ ] Backup: screenshots or a screen recording of every case, in case the laptop or the network fails.
- [ ] Mock mode (`npm run dev:mock`) works offline for the three cases, but has no assistant and no typed-in cases. Use it only as a fallback.

**Who does what:** one person clicks, one person talks. The clicker never talks while clicking.

---

## Opening (20 seconds)

> "From January, Swiss pharmacists can vaccinate everyone over 16 at the cost of basic insurance. But the answer to 'can I give this, here, today, and who pays?' is spread across a 50-page vaccination plan, the insurance rules and 26 cantonal lists. Our Navigator gives the pharmacist a sourced answer in under 30 seconds. Three cases."

---

## Case 1: The GSK example (German, Zurich, no booklet)

**Story:** "A 55-year-old walks in and wants flu and shingles today. Allowed? Covered? Can I give it in my canton?"

| # | Click | Expected on screen | Say |
|---|---|---|---|
| 1 | Start → **GSK-Beispiel** | **Kanton ZH**, **DE** active | "The pharmacy is set up for Zurich." |
| 2 | Questions, in this order: *Geschwächtes Immunsystem …?* · *Chronische Krankheit?* · *Frühere starke Impfreaktion?* · *Heute krank oder Fieber?* → **Nein** each | No pregnancy question: from 55 it is not asked | "It asks the hard stops first, and only questions that can still change the answer." |
| 3 | Result | Above the table: *Kein Impfausweis: nur die angefragten Impfungen wurden geprüft.* Two amber rows. **Grippe:** fällig · *Möglich, mit Hinweis* · *nicht von der OKP gedeckt*. **Gürtelrose:** nicht fällig | "Flu is possible here, but basic insurance doesn't pay at 55 without a risk. Shingles is not recommended yet." |
| 4 | Click the **Grippe** row | *Grippeimpfung auf Wunsch möglich (keine Risikogruppe).* · *Nicht von der OKP bezahlt …: Die OKP zahlt die Grippeimpfung nur ab 65 Jahren und für Risikogruppen.* plus the verbatim quotes with page | "Every line cites the official page, word for word." |
| 5 | Click the **Gürtelrose** row | *Unter 65 Jahren ohne Immunschwäche nicht empfohlen.* plus the quote | — |

---

## Case 2: Booklet B2 Rochat (French, Neuchâtel)

**Story:** "Monsieur Rochat, 67, from Neuchâtel, brings his paper booklet, in French."

| # | Click | Expected on screen | Say |
|---|---|---|---|
| 1 | Start → **Carnet B2 Rochat** | **Canton NE**, **FR** active, booklet read: 7 entries, 2 to confirm (reading confidence below 80 %) | "The booklet is read. Two entries are uncertain, and the tool won't guess." |
| 2 | 1977 row (*« 1977 rappel Tétanos (recopié, sans timbre) »*) → **confirm** | Tag *confirmé* | "Copied in later, without a stamp. The pharmacist decides." |
| 3 | 2025 *Spikevax* row (*« … (page « Grippe ») »*) → **confirm** | — | "A COVID vaccine written on the flu page. We flag it; we don't silently fix it." |
| 4 | Questions → **Non** each (immune system, severe reaction, ill today, chronic illness, recent injury, TBE risk area) | — | — |
| 5 | Result: summary line **3 possible ici aujourd'hui · 1 avec remarque ou plus tard · 1 avis médical · 3 rien à faire** | 🔴 **Pneumocoques**: à faire · *Médecin nécessaire* · *pas sur la liste du canton NE* · pris en charge par l'AOS. 🟢 **Grippe**, **COVID-19**, **Diphtérie-tétanos**: *Possible ici aujourd'hui*, AOS. 🟡 **Zona**: *pas dû 15.12.2026* | "Three vaccines today, all covered. Pneumococcal goes to the doctor, because Neuchâtel doesn't allow it in pharmacies. The second shingles dose: from 15 December." |
| 6 | Point at *Donnée cantonale incertaine* | On every row in NE | "For Neuchâtel the cantonal text and the pharmaSuisse overview disagree. We show it and follow the cantonal text, never the friendlier one." |
| 7 | Click **Zona** | Calculation: *1 dose(s) sur 2 trouvée(s) · Dernière dose (dose 1) : 15.10.2026 · Plus l'intervalle recommandé : 2 mois · Prochaine dose dès le : 15.12.2026*, quotes | "It shows how the date was calculated." |
| 8 | Click **DE** in the header | Same rows, same colours, in German | "Same answer in German. The rules return codes, not sentences, so the languages can't disagree." |

---

## Case 3: Booklet B5 Morand (French, Vaud): doctor needed

**Story:** "Léa, 19, from Lausanne, wants her second meningococcal B dose."

| # | Click | Expected on screen | Say |
|---|---|---|---|
| 1 | **Effacer la session** → **Carnet B5 Morand** | **Canton VD**, 3 entries, all read with certainty | — |
| 2 | Questions: *Enceinte …?* · *Système immunitaire affaibli …?* · *Forte réaction …?* · *Malade ou fièvre aujourd'hui ?* → **Non** each | — | — |
| 3 | Result: **1 avis médical** | 🔴 **Méningocoques**: rattrapage · *Médecin nécessaire* · *pas sur la liste du canton VD* · *Donnée cantonale incertaine* · pris en charge par l'AOS | "She's due and insurance would pay, but Vaud doesn't allow it in pharmacies. The tool says so, and why." |
| 4 | Click the row | *Méningocoques ACWY : 1 dose sur 1, schéma complet.* · *Méningocoques B : 1 dose(s) sur 2 · Dernière dose (dose 1) : 12.09.2026 · intervalle 1 mois · Prochaine dose dès le : 12.10.2026*. Reason: catch-up recommended until the 20th birthday | "Two series, ACWY and B, worked out separately from the booklet." |

---

## The assistant (1 minute): general questions, with sources

Open **Allgemeine Fragen zu Impfungen / Questions générales sur les vaccins** (top left).

| # | Ask | Expected | Say |
|---|---|---|---|
| 1 | *Ab welchem Alter wird die Impfung gegen Herpes Zoster empfohlen?* | *… für immunkompetente Personen ab dem Alter von 65 Jahren empfohlen [P1]*, with the passage, a score per sentence, and what was sent | "Answered from the official documents, every sentence with its source and how well it matches." |
| 2 | The same in French: *À partir de quel âge le vaccin contre le zona est-il recommandé ?* | The same answer, in French | "Same answer in French: the question takes the same path as in German." |
| 3 | *Was sind die häufigsten Nebenwirkungen der Herpes-Zoster-Impfung?* | *Die offiziellen Dokumente beantworten das nicht eindeutig. Ich weiss es nicht.* plus the closest passages | "When the documents don't say it, it says 'I don't know' and shows where to look." |
| 4 | *Kann ich Grippe mit Covid impfen?* | Answered by the **rules**, not the model: same visit possible | "Questions about this patient's permission, due date or coverage never go to the model." |

Model answers vary slightly between runs. Ask the four questions once before the demo.

---

## Patient sheet (30 seconds)

After case 2: **Fiche patient** → language buttons **DE FR EN IT** (choose several) → **Imprimer / enregistrer en PDF**.

> "For the patient: plain words, no brands, the next date with a calendar QR code, in as many languages as they need, one page each. Nothing is stored."

---

## The jury's live test: "change one fact" or "switch the language"

The jury uses its own cases, then changes one fact. **No restart needed:** in **Ihre Antworten / Vos réponses** below the result, click the other answer. The result is recalculated at once.

| Jury changes… | What to do | What happens (checked against the engine) |
|---|---|---|
| **The language** | **DE / FR / EN / IT** in the header | Same result, other language. |
| **"Immunocompromised"** (case 1) | *Geschwächtes Immunsystem* → **Ja** | Both rows 🔴: *Immunschwäche: Die Impfung muss ärztlich angeordnet werden.* (medical order). Back with **Nein**. |
| **"Chronic illness"** (case 1) | *Chronische Krankheit* → **Ja** | Flu: *Grippeimpfung jährlich empfohlen bei chronischer Erkrankung …*, **covered by basic insurance**, possible here. |
| **"The 1977 entry isn't valid"** (case 2) | **Modifier les inscriptions du carnet** → 1977 row → **reject** | Diphtérie-tétanos 🔴: *Moins de 3 doses dT documentées : le rattrapage de la primovaccination nécessite une évaluation médicale.* |
| **"Serious heart condition"** (case 2) | *Maladie chronique* → **Oui** | Two new questions: meningococcal risk, and RSV high risk (table 3). RSV high risk → **Oui** → RSV: *recommandée : 65–74 ans avec risque élevé*, **not covered**, and not on Neuchâtel's list. |
| **"She's pregnant"** (case 3) | *Enceinte* → **Oui** | *Grossesse : la vaccination doit être prescrite par un médecin.* (medical order). |
| **A new person, typed in** | **Neue Beratung** → age, sex, vaccines, booklet | Works with the real engine, all eight vaccines. Without a booklet the answer covers only the vaccines asked about. |

If a change flips a hard stop back to "no", any question skipped before is asked now, then the result appears.

---

## Close (20 seconds)

> "Every answer cites the official page, word for word. When the sources say 'doctor', it refers; when a booklet entry is unclear, it asks instead of guessing. The same answer in German and French. Nothing is stored. The pharmacist decides; the Navigator makes sure they decide on the right facts, in 30 seconds."

---

## Still open before the demo

1. **Reading a photo takes 20–60 s per page** with the local reader (`reader/README.md`). Dominik is measuring it. The safety questions are asked while the booklet is read. *(WP3)*
2. **Assistant answers vary slightly between runs.** Rehearse the four questions above once. *(WP2)*
3. **The click order before the result** (booklet → questions → details) was not clicked through for this update. Rehearse it once and correct the labels here. *(WP4)*

Done since the first version:
- Changing one answer no longer means restarting the case.
- The "TODO source" text for side effects is replaced by a pointer to the package leaflet.
- All eight vaccines have rules, so typed-in cases work.
- Year-only booklet dates are asked about, not guessed.
- Case 3 shows the catch-up again: "Menveo ACWY" is now recognised as the ACWY series.
