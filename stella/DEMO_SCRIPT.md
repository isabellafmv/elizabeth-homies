# Demo script: Trusted Vaccine Navigator

**For:** whoever presents the live demo, and whoever rehearses with them. **Owner:** Stella (WP4).
**Length:** about 4 minutes for the three cases, plus time for the jury's live test.
**Target:** each case answered in **under 30 seconds** on the on-screen timer.

The screen text quoted below is what the app shows in mock mode (`npm run dev:mock`). Re-check it once the real API answers every vaccine: the engine's wording may differ.

---

## Before the demo (10 minutes before)

- [ ] Start the app: `cd web` → `npm run dev:mock` → open <http://localhost:5173/?canton=ZH>
  - With the real engine instead: start the API (`uvicorn api.main:app --reload`), then `npm run dev`.
- [ ] Checks: `npm run build && npm run lint && npm run check:i18n` must all pass (and `pytest -q` from the repo root if the API is used)
- [ ] Rehearsal links: `/?case=gsk`, `/?case=rochat`, `/?case=morand` start a case; add `&skip=1` to jump to the result
- [ ] Browser zoom at 125–150 % so the jury can read the cards; full screen (F11)
- [ ] Click **Sitzung löschen / Effacer la session** so no earlier case is showing
- [ ] Wi-Fi can be off in mock mode: the app needs no internet (mention this, it's a privacy point)
- [ ] Backup: screenshots or a screen recording of all three cases, in case the laptop fails

**Who does what:** one person clicks, one person talks. The clicker never talks while clicking.

---

## Opening (20 seconds)

> "From January, Swiss pharmacists can vaccinate everyone over 16 at the cost of basic insurance. But the answer to 'can I give this, here, today, and who pays?' is spread across a 50-page vaccination plan, the insurance rules and 26 cantonal lists. Our Navigator gives the pharmacist a sourced answer in under 30 seconds. Three cases."

---

## Case 1: The GSK example (German, Zurich, no booklet)

**Story:** "A 55-year-old walks in and wants flu and shingles today. Allowed together? Covered? Can I give it in my canton?"

| # | Click | Expected on screen | Say |
|---|---|---|---|
| 1 | Start screen → **GSK-Beispiel: 55 Jahre, möchte Grippe- und Gürtelrose-Impfung** | Header: **Kanton: ZH**, **DE** active, timer starts | "The pharmacy is set up for Zurich." |
| 2 | **Schwanger oder möglicherweise schwanger?** (red tag *Ausschlusskriterium*) → **Nein** | Next question | "It asks hard stops first, and only questions that can still change the answer." |
| 3 | **Geschwächtes Immunsystem …?** → **Nein** · **Chronische Krankheit?** → **Nein** | Result page, timer stops | — |
| 4 | Point at the two **amber** cards | **Grippe:** "Unter 65 ohne Risikofaktor: erlaubt, aber nicht bezahlt." · **Gürtelrose:** "Unter 65 Jahren ohne Immunschwäche nicht empfohlen." Chips: *in ZH erlaubt* · *nicht von der OKP gedeckt* | "Both allowed in a Zurich pharmacy, but basic insurance pays neither at 55." |
| 5 | Gürtelrose → **Berechnung zeigen** | Steps: age 55 · recommended from 65, or from 50 with immunodeficiency · **can be given together with other inactivated vaccines** · sources as **verbatim quotes**: Impfplan p. 15 and 24, KLV reference p. 19 | "Every line is cited, word for word, to the page." |

**Expected time:** about 12 s.

---

## Case 2: Booklet B2 Rochat (French, Neuchâtel)

**Story:** "Monsieur Rochat, 67, from Neuchâtel, brings his paper booklet, in French."

| # | Click | Expected on screen | Say |
|---|---|---|---|
| 1 | Start screen → **Carnet B2 Rochat (NE, en français), 67 ans** | **Canton: NE**, **FR** active, *Vérifier le carnet de vaccination* with 7 entries; 2 highlighted in yellow with their reading confidence | "The booklet is read; two entries are uncertain, and the tool won't guess." |
| 2 | 1977 row: *Lu : « 1977 rappel Tétanos (recopié, sans timbre) »* → **Correct** | Tag *confirmé* | "This one was copied in later, without a stamp. The pharmacist decides." |
| 3 | 2025 *Spikevax*: *Lu : « … (page « Grippe ») »* → **Correct** | **Voir le résultat** becomes active | "A COVID vaccine written on the flu page. We flag it, we don't silently fix it." |
| 4 | **Voir le résultat** → *Système immunitaire affaibli … ?* → **Non** → *Maladie chronique ?* → **Non** | Result page (no pregnancy question: he's male) | — |
| 5 | Walk down the cards | 🔴 **Pneumocoques**: "Recommandé une fois dès 65 ans, mais pas en pharmacie dans le canton NE." · 🟢 **Diphtérie-tétanos**: "Rappel dû depuis le 07.09.2024." · 🟢 **Grippe** · 🟢 **COVID-19** · 🟡 **Zona**: chip *Dès le 15.12.2026* · *Rien à faire (3)* | "Three vaccines today, all covered. One for the doctor, because Neuchâtel doesn't allow it in pharmacies. And the second shingles dose: not yet." |
| 6 | Zona → **Afficher le calcul** | 1 dose(s) sur 2 trouvée(s) · Dernière dose (dose 1) : 15.10.2026 · Plus l'intervalle recommandé : 2 mois · Prochaine dose dès le : 15.12.2026 · quotes | "It shows how the date was calculated." |
| 7 | Zona → **Pour la patiente / le patient** | Plain-language text, reminder "Dès le 15.12.2026", **Télécharger l'entrée de calendrier (.ics)** | "And for the patient: why, in plain words, plus a calendar reminder for the next dose." |
| 8 | **← Retour au résultat** → click **DE** | Same cards, same colours, now in German | "Same answer in German. The rules return codes, not sentences, so the languages can't disagree." |

**Expected time:** about 25 s (the two confirmations take the longest).

---

## Case 3: Booklet B5 Morand (French, Vaud): doctor needed

**Story:** "Léa, 19, from Lausanne, wants her second meningococcal B dose."

| # | Click | Expected on screen | Say |
|---|---|---|---|
| 1 | **Effacer la session** → **Carnet B5 Morand (VD, en français), 19 ans, 2e dose de Bexsero** | **Canton: VD**, 3 entries, all read with certainty, **Voir le résultat** active | — |
| 2 | **Voir le résultat** → *Enceinte … ?* → **Non** → *Système immunitaire affaibli … ?* → **Non** | Result page | — |
| 3 | Point at the red card | 🔴 **Méningocoques**: "2e dose due depuis le 12.10.2026, mais pas en pharmacie dans le canton VD." | "She's due, and insurance would pay, but Vaud doesn't allow it in pharmacies. The tool says so, and why." |
| 4 | **Afficher le calcul** | 1 dose sur 2 · Dernière dose (dose 1) : 12.09.2026 · Intervalle minimal : 1 mois · Due depuis le 12.10.2026 · Rattrapage jusqu'au 20e anniversaire (30.09.2027) | "And the deadline: catch-up only until her 20th birthday." |

**Expected time:** about 8 s.

---

## The jury's live test: "change one fact" or "switch to French"

The jury uses its own cases, then changes one fact. **No restart needed:** scroll to **Ihre Antworten / Vos réponses** at the bottom of the result page and click the other answer. The result is recalculated at once and the timer restarts.

> "Change one fact: one click, new answer, new timer."

| Jury changes… | What to do | What happens |
|---|---|---|
| **The language** | Click **DE / FR / EN / IT** on any screen | Same result, other language. English and Italian are the bonus languages: show one if there's time. |
| **"The patient is immunocompromised"** (case 1) | *Ihre Antworten* → *Geschwächtes Immunsystem* → **Ja** | Red banner **An Ärztin/Arzt überweisen** – "Immunschwäche: Die Impfung muss ärztlich angeordnet werden." with the verbatim BAG quote; both cards red. Click **Nein** to go back. |
| **"The patient has a chronic illness"** (case 1) | *Ihre Antworten* → *Chronische Krankheit* → **Ja** | Flu turns 🟢 "Risikogruppe: empfohlen und von der Grundversicherung bezahlt." |
| **"The 1977 entry isn't valid"** (case 2) | **Modifier les inscriptions du carnet** → 1977 row → **modifier** → **Rejeter** → **Voir le résultat** | dT turns 🔴 "Moins de 3 doses documentées : le rattrapage nécessite une prescription médicale." |
| **"He has a serious heart condition"** (case 2) | *Vos réponses* → *Maladie chronique* → **Oui** | RSV turns 🔴: recommended, but not on Neuchâtel's list |
| **"She's pregnant"** (case 3) | *Vos réponses* → *Enceinte* → **Oui** | Red banner **Orienter vers un médecin**: "Grossesse : la vaccination doit être prescrite par un médecin." |
| **A new person, typed in** | **Neue Beratung erfassen** → age, sex, vaccines, booklet | **Needs the real API** (`npm run dev`): mock mode only shows "not calculated". Without a booklet the answer is "doctor needed" (unknown vaccination status, BAG commentary p. 3). |
| **The typed-in age or canton** | **Eingabe ändern** → change the field | New result for the changed data |

If a change flips a hard stop back to "no", any question that was skipped before is asked now, then the result appears.

---

## Close (20 seconds)

> "Every answer cites the official page, word for word. When the sources say 'doctor', it refers; when a booklet entry is unclear, it asks instead of guessing. Nothing is stored. The pharmacist decides; the Navigator makes sure they decide on the right facts, in 30 seconds."

---

## Gaps found while writing this script (fix before the demo)

1. ~~Changing one answer means restarting the case.~~ **Done.**
2. **The patient screen shows a red "TODO source" for side effects.** Fill it from the official product information, or hide the section for the demo. *(WP4)*
3. **The "MOCK" banner and MOCK source placeholders.** Only shingles and the hard stops have real rules and quotes so far. Once WP1/WP2 have the rules, run the demo with `npm run dev` against the API.
4. **Typed-in cases need the real API.** The jury will test unseen cases, so the rules for all eight vaccines are the team's critical path. *(WP1, WP2)*
5. **Photo upload works only with the API** (`/read-booklet`, mock reader returns B2). The jury brings an unseen booklet, so the reader has to be connected, or the presenter types the entries in. *(WP3)*
6. **Year-only booklet dates.** The contract's `HistoryEntry.date` is a full date, so "1977" shows as 01.01.1977 (the reader's text "1977 …" is shown next to it). A `date_precision` field would fix this. *(contract, all)*
