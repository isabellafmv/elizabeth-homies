# Trusted Vaccine Navigator: three solution ideas

Dec 4, 2026 · @isabella

## Recommendation in short

Build **Idea 1, the Rule Ledger**, as the backbone, put **Idea 3's adaptive questions and result card** on top as the interface, and ship a lean **confirm-first booklet reader from Idea 2**. Every team must build all three parts, so the ideas below differ in where they put the strength, not in scope. Accuracy and safety carry 70% of the judging, so the team that wins is the one whose answers come with a receipt. Pitch line: *"Every answer has a receipt."*

## What the GSK representative told us (4 Dec)

My reading of the team's sketch notes from the conversation. Where a note was ambiguous, the reading is marked.

- **Trust is the real problem, not information.** The digital vaccination record failed around COVID after a data leak, and people stopped trusting it. *Consequence:* privacy is not a footnote, it is our opening argument. Nothing is stored, the paper booklet stays the record, and the photo is read and then discarded.
- **Delete quickly, or keep it in the system?** This was raised as an open question. *Our answer:* delete by default at the end of the counter session, with a visible "clear session" button. The patient takes the result home on paper or as a calendar reminder, not in our database.
- **Recommendations change.** *Consequence:* the versioned Rule Ledger with sources and dates is exactly the right backbone; show a live rule update in the demo.
- **Customer ↔ pharmacist: the pharmacist must answer.** The tool supports the conversation; it never talks to the patient on its own and never makes the decision.
- **Patient interface: "Why?"** The patient wants to know why a vaccine is or isn't due. *Consequence:* Part A gets more weight: a "Why?" screen in lay language (DE/FR), one sentence per vaccine, with the source behind a tap.
- **Hallucination.** The main fear about AI here. *Consequence:* the pitch must show exactly where a language model is used (reading the booklet, phrasing) and where it is not (every decision, date and permission). Verdict text comes from fixed templates, not free generation.
- **Pharmacy inventory → no recommendation.** *My reading:* the tool must not link answers to what the pharmacy has in stock or steer towards a product. Answers stay at vaccine level ("shingles vaccine"), never brand level. We drop any inventory integration from the roadmap.
- **Vaccine combinations are okay.** Saying which vaccines can be given together at the same visit is wanted (e.g. the "flu and shingles today?" question). *Consequence:* add co-administration as its own rule layer with a source per pair; where the documents are silent, the tool says "I don't know, check the product information".

**What this changes in the plan:** the recommendation stands, and it gets sharper. Lead the pitch with trust (privacy, sources, no hallucination), add a "clear session" moment and the patient "Why?" screen to the demo, add the co-administration layer to Person A's rules, and drop inventory or product features entirely.

**CyberSeal goal.** CyberSeal is a Swiss label for *IT service providers*, not for software products: the company that runs the service is audited (about 4.5 months and CHF 4,900 in one published case). A 36-hour prototype can't be "CyberSeal approved". The honest, still strong claim is **"designed for CyberSeal"**: whoever operates the tool in pharmacies gets audited, and our architecture makes that easy. In the pitch: no persistent patient data, processing in memory, Swiss hosting, no third-party tracking, encrypted transport, audit log of rule versions (not of patients), access only for authenticated pharmacy staff. For the product itself, the matching route is a data protection certification under the Swiss data protection act via the federal data protection commissioner (FDPIC).

**Pharmacy location sets the canton.** Cantons authorise pharmacists to vaccinate on their territory (Art. 24 para. 3 HMG, see National\_2027), so the canton that counts is where the pharmacy is, not where the patient lives. Each pharmacy (or device) has a profile with its canton, set once at setup; every answer is checked against that canton's row in the cantonal table. Benefits: one less question at the counter, no patient address needed (privacy), and the result card always says "allowed in *this* pharmacy (canton X)". Demo moment: the same patient at a pharmacy in Zürich vs Neuchâtel gets a different permission answer for pneumococcal. A pharmacy chain with branches in several cantons gets one profile per branch.

## The brief in one paragraph

From 1 January 2027, qualified Swiss pharmacists can give Art. 12a KLV vaccinations to people aged 16+ at OKP cost without a prescription, but each canton decides what its pharmacies may give. The task is a navigator that answers in under 30 seconds: due or not, which vaccine, allowed in this pharmacy or doctor needed, and why. Three mandatory parts: **counter assistant** (core), **patient explainer** (Part A), **booklet reader** (Part B). Must-haves: exact source passage with document, version and date; an honest "I don't know"; a "Show calculation" button for at least two vaccines; rules coded explicitly (plain RAG is not enough); DE and FR with the same answer; no brands, no diagnosis; nothing stored. Judging: Accuracy & sourcing 40%, Safety & feasibility 30%, Pharmacist usability 20%, Creativity 10%. Use 5 December 2026 as "today".

**Scope mismatch to clear at kick-off:** the case page lists 6 core vaccines, while the README and the GSK deck list 8 (adding meningococcal and RSV). Plan for 8, build the 6 first.

## What the data pack gives us, and the traps in it

**Sources:** Schweizerischer Impfplan 2026 (D01, recommendations and intervals), KLV Art. 12a reference document of 01.01.2027 (D02, what OKP pays), BAG commentary on the KLV changes (D03, cases still needing a medical order), pharmaSuisse canton overview of 11.11.2026 (D04), BAG RSV bulletin 2026 (D05). The cantonal table is already machine-readable: 208 rows keyed `canton|vaccine` with permission, minimum age, prescription rule, note, source URL and source date, plus a `National_2027` sheet with the federal rules. Five fictional booklets (ZH, NE, BE, VS, VD; two in French).

**Traps worth turning into demo moments:**

- **Conflicting sources in NE.** The cantonal arrêté (05.09.2023) and pharmaSuisse disagree on pneumococcal, meningococcal and the shingles age limit. The table uses the cantonal text; the tool should show both and say which wins and why.
- **GR allows "follow-up doses only"** for dTpa, pneumococcal and meningococcal: the answer depends on whether a first dose is in the booklet.
- **Weak or stale sources.** GL relies on a 2020 text; AI and JU are pharmaSuisse-only with unchecked general conditions; the GE page still states the pre-2027 prescription rule. These should lower the answer's confidence and say "check with the cantonal pharmacist".
- **Covered is not the same as recommended.** RSV is recommended for some older adults but, per D05, not reimbursed for non-pregnant persons from 2026 until further notice.
- **Medical-order cases** (National\_2027): immunodeficiency, pregnancy, unknown status without a record, live vaccines, post-exposure, catch-up of basic dT/polio immunisation. These are hard stops.
- **The GSK example case is a trick question.** "55-year-old wants flu and shingles": shingles is recommended from 65 for immunocompetent people, and from 50 only with immunodeficiency (D01), and immunodeficiency needs a medical order. So the honest answer is "flu yes; shingles not recommended if healthy, doctor needed if immunocompromised".
- **Booklet messiness.** B1 Meier has two FSME stickers with the identical lot VR2Q41 and short dates like "3.4.15" and "19/1/16". B2 Rochat has a COVID dose (Spikevax) written on the influenza page and Shingrix dose 1 on 15.10.2026, so dose 2 is due from 15.12.2026 (scheme 0 and 2 months, D01). dT boosters run every 20 years from 25 to 64 and every 10 years from 65, with the age at the dose setting the interval (D01).

## Idea 1: Rule Ledger, a source-locked rules engine

**Problem it solves:** the 70% of the score that is accuracy and safety, and the explicit "plain RAG is not enough" requirement.

**How it works:** every medical, insurance and cantonal rule is one row in a versioned ledger (YAML or JSON): rule id, condition on patient facts, outcome, and a citation with document id, page, verbatim passage in the source language, version and date. Rules are evaluated in three layers: **recommended?** (D01, D05) → **covered by OKP / medical order needed?** (D02, D03, National\_2027) → **allowed in this canton?** (cantonal table). A conflict resolver applies an explicit precedence (official document > cantonal text > pharmaSuisse) and shows both sources when they disagree. Any fact the rules need but don't have produces "I don't know" plus where to check. An LLM is used only to turn free text into structured facts and to phrase the explainer from fixed templates; it never decides.

**Data used:** D01 to D05, all four sheets of the cantonal table, the metadata file for versions and dates.

**36-hour demo:** a web app. Run the GSK example (55, ZH, flu + shingles) and get the nuanced answer above with source passages. Flip the canton to NE and GR to show the answer change and the conflict panel. Press "Show calculation" for the dT booster and the shingles second dose. Close with a green golden-case test suite (20 to 30 cases built from the brief and the booklets) and a "what if the canton changes its list tomorrow" edit to one ledger row that instantly changes the answer.

**Judging strengths:** maps directly onto Accuracy & sourcing and Safety & feasibility; makes the "explain how your rules are built" part of the pitch easy; strong update and deployment story (rules are data, reviewable by a pharmacist).

**Risks:** encoding 8 vaccines × 3 layers eats most of the 36 hours; the UI can look dry; if it is the only focus, the booklet reader ends up thin.

## Idea 2: Booklet-first, "scan, confirm, decide"

**Problem it solves:** in real life the counter conversation starts with an incomplete, handwritten paper booklet, which is also the hardest technical part.

**How it works:** a photo goes to a vision model that extracts each row (page heading, date, product or brand, lot, stamp) with a confidence per field. A brand-to-antigen table maps names like Vaxigrip, Spikevax, Shingrix, FSME-Immun or Boostrix to the vaccine, so brands appear only as read evidence, never as advice. The pharmacist sees uncertain fields in red next to a crop of the original image and confirms or corrects them in one tap. The confirmed timeline goes into the rules engine, which returns per vaccine: up to date, booster due, catch-up needed or information missing, each with "Show calculation". Clever checks: page heading vs content mismatch (COVID on the flu page), duplicate lot numbers, date normalisation, and illegible entries become "information missing" instead of a guess.

**Data used:** the five booklets, the brand map (built by the team, sourced to D01 or product information), D01 intervals, the cantonal table.

**36-hour demo:** upload B2 Rochat (French, NE). The tool finds Shingrix dose 1 on 15.10.2026 and says dose 2 is due from 15.12.2026, with the calculation and the D01 passage; it flags the Spikevax entry on the flu page; it confirms NE allows shingles in pharmacies. The patient explainer appears in French and German side by side.

**Judging strengths:** the most visual and memorable demo; strong Creativity (messy handwriting is named as a hard part); it is literally the second example on the GSK use-case slide.

**Risks:** vision errors can happen live on stage; five booklets invite overfitting; the counter logic still has to exist underneath, so the rules work is the same, just hidden.

## Idea 3: 30-second Counter Copilot

**Problem it solves:** pharmacist usability: a queue at the counter, and the need to ask only the questions that matter.

**How it works:** the same rules engine, but the question order is computed. The engine knows which facts are still missing for each decision and asks the one that settles the most (for example, in NE pneumococcal is "doctor needed" whatever the risk factors, so it never asks about them). Hard stops come first (pregnancy, immunodeficiency, no record). The result is one card: a traffic light per vaccine, "allowed here / doctor needed", "covered by OKP / not covered" (RSV), and one line of why. The patient explainer is a short neutral page in DE, FR, EN and IT with a QR code that downloads a calendar reminder for the next dose, so nothing is stored.

**Data used:** the cantonal table, National\_2027, D01 to D03.

**36-hour demo:** a visible stopwatch; three counter cases back to back (one German, one French, one that ends in "doctor needed"), each under 30 seconds.

**Judging strengths:** Usability (20%) and Creativity; a strong, memorable pitch; a believable deployment story (a tablet at the counter, linked to the pharmacy software later).

**Risks:** it can look like "just a chatbot", and judges are primed against that; if the rules underneath are thin it loses on the 70%; adaptive question ordering is extra work.

## Side by side

|  | Accuracy & sourcing (40%) | Safety & feasibility (30%) | Usability (20%) | Creativity (10%) | Build risk in 36 h |
| --- | --- | --- | --- | --- | --- |
| 1. Rule Ledger | Strongest | Strongest | Medium | Medium | Medium: rule volume |
| 2. Booklet-first | Strong if reader holds | Medium | Strong | Strongest | High: live vision errors |
| 3. Counter Copilot | Depends on rules | Medium | Strongest | Strong | Medium |

## Recommended build: Ledger core, Copilot front, lean reader

The hybrid keeps the score-heavy core of Idea 1 and borrows the cheapest high-impact pieces of the other two: Idea 3's one-card result and "ask only what matters" (a simple version: skip questions whose answer can't change the outcome), and Idea 2's confirm-first reader without trying to perfect handwriting.

**Team split:** see the four work packages below.

**What to say in the pitch about upkeep:** rules are data with a source and a date, so when a canton or the BAG updates a document, a pharmacist edits a row, the golden cases re-run, and every affected answer is visible before it goes live.

## Counter flow: scan, calculate, forget

The team's model: the patient's data is only used to calculate what is needed, and is never stored.

1. **Scan.** The pharmacist photographs the booklet. The reader extracts each vaccine, date and dose number.
2. **Confirm.** Unclear entries are shown next to the image crop; the pharmacist confirms or corrects them in one tap.
3. **Ask.** Only the questions that can still change an answer, hard stops first (see below).
4. **Answer.** One card per vaccine: due or not, next date, allowed in this pharmacy or doctor needed, covered or not, with source and calculation.
5. **Explain.** The patient "Why?" screen, plus an optional QR code with a calendar reminder that lives on the patient's phone.
6. **Forget.** "Clear session" (and an automatic timeout) wipes the photo, the history and the answers.

**Questions the rules actually need** (the booklet already gives vaccines and dates):

- **Date of birth or age**, if it isn't on the booklet's first page. Drives every age rule (16+, 65+ for shingles and influenza, dT interval 20 vs 10 years).
- **Pregnant or possibly pregnant?** A hard stop: medical order needed (National\_2027). Asked of anyone who could be pregnant, rather than inferred from gender. Gender itself changes almost nothing for these eight adult vaccines, so it is not asked separately.
- **Weakened immune system, or medicines that weaken it?** A hard stop for pharmacy vaccination, and it changes the shingles and pneumococcal recommendations.
- **Chronic illness** (heart, lung, diabetes, kidney and so on): makes influenza, COVID-19 and pneumococcal recommended below 65.
- **Feeling unwell or fever today? Previous reaction to a vaccine?** Standard safety checks before any vaccination.
- **Recent injury?** Tetanus after an injury is post-exposure; a pharmacy may only do it if basic immunisation is complete.
- **Lives or spends time outdoors in a TBE risk area?** Only asked for TBE.

The interface skips any question whose answer can't change the result for the vaccines in question.

**Where the data goes, honestly:** "not stored" also has to hold for the booklet-reading model. Use either a model hosted in Switzerland or the EU with zero data retention, or on-device recognition. No logs contain patient data; only the rule versions used are logged. This is the part a CyberSeal auditor and the judges will ask about.

**What model the scanning needs.** Reading a vaccination booklet is a narrow task, not general handwriting recognition. The page heading says which vaccine it is, most entries are printed stickers with a barcode, and the handwriting is mostly dates and a small, known list of product names. So the pipeline is: (1) decode sticker barcodes without any AI; (2) a small open OCR vision-language model (roughly 1 to 4 billion parameters) reads the rest; (3) the output is matched against the known product list and date formats; (4) the pharmacist confirms anything uncertain. Models of about 1B parameters run on an ordinary computer's processor; 3 to 4B models want an Apple Silicon machine with 16 GB or more, or a small GPU. That is feasible in one pharmacy, but the realistic deployment is the pharmacy software vendor or chain hosting it in a Swiss data centre (which is also the company that gets CyberSeal). For the hackathon: demo with a strong hosted model on the fictional booklets behind a swappable interface, and show one booklet read by a small local model as proof.

## Tech stack and repo (decided 4 Dec)

- **Frontend:** React + Vite + TypeScript. DE/FR text from template files (`web/i18n`). Patient PDF and QR built in the browser; print option for patients who prefer paper.
- **Backend:** FastAPI + Pydantic, stateless, no database. OpenAPI types generated for the frontend.
- **Rules:** YAML, one file per vaccine, validated against the Pydantic schema; every rule carries citations (doc id, page, exact quote).
- **Sources:** PDFs extracted to text per page; a test checks that every quoted passage really appears on the cited page.
- **Booklet reader:** one interface, two adapters: hosted vision model for the demo, small local model as proof.
- **Tests:** pytest golden cases on every push.
- **Out of scope for the hackathon:** inventory, insurance billing, RAG for decisions (RAG only as a labelled document search, if time allows).
- **Repo:** private (the data pack must stay in the team), monorepo: `contracts/`, `engine/` (WP1), `cantons/` + `sources/` + `api/` (WP2), `reader/` (WP3), `web/` (WP4), `tests/golden/`, `scripts/`.

## Work packages

Four packages, one owner each, built in parallel against shared data contracts. Hours count from the team's start (H0).

### Shared contracts (everyone, H0 to H2)

Agree these four JSON shapes first, so nobody waits for anyone else. Commit them with one hand-written example each.

- **PharmacyProfile:** `{ canton, branch_name, language }`. Set once at setup; the canton drives every permission check.
- **PatientFacts:** `{ age, pregnant, immunodeficiency, risk_conditions[], history[] }`, where each fact can be `yes / no / unknown`, and each history entry is `{ vaccine, product, date, dose_no, origin: booklet|stated, confidence }`.
- **VaccineAnswer** (one per vaccine): `{ vaccine, status: due | not_due | booster_due | catch_up | info_missing | doctor_needed, next_date, okp: covered | not_covered | medical_order, canton: allowed | not_in_list | follow_up_only | uncertain, reasons[], calculation[], citations[] }`. Reasons are template ids with parameters, never free text.
- **Citation:** `{ doc_id, page, passage, version, date, url }`, with doc ids from 04\_Sources\_metadata (D01 to D05, T01).

Also at H0: list 20 to 30 **golden cases** (input facts plus expected answer). Sources: the GSK example (55, flu + shingles), the five booklets, each National\_2027 medical-order case, and the cantonal traps (NE, GR, GL, AI/JU, GE).

### WP1: Rules engine (medical, insurance, co-administration)

- **Goal:** given PatientFacts, return the medical status, next date, OKP coverage and calculation for each vaccine, with citations.
- **Inputs:** D01 Impfplan, D02 KLV reference document, D03 commentary, D05 RSV bulletin, National\_2027 sheet.
- **Builds:** one rule file per vaccine (order: influenza, COVID-19, dT(pa), shingles, TBE, pneumococcal, then meningococcal and RSV); hard stops that return `doctor_needed` (pregnancy, immunodeficiency, unknown status without record, live vaccine, post-exposure, catch-up of basic dT/polio); co-administration rules; "I don't know" outcomes when a needed fact is missing; calculation steps for at least dT and shingles.
- **Done when:** every golden case for the core six passes, and each answer carries at least one citation with page and passage.

### WP2: Canton layer, sources and quality

- **Goal:** answer "may this pharmacy give it here?", back every claim with an exact source, and prove correctness.
- **Inputs:** 02\_Cantonal\_table (Rules, Cantons, National\_2027), 04\_Sources\_metadata, the five PDFs.
- **Builds:** cantonal table loaded to JSON keyed by `canton|vaccine`; pharmacy profile and canton lookup; conflict resolver (official document > cantonal text > pharmaSuisse) that shows both sources; confidence flags for GL, AI, JU, GE and NE; GR "follow-up doses only" logic using the history; the citation store (PDF text by page, so the source panel can show the exact passage); the API that merges WP1 and canton results into VaccineAnswer; the golden-case test runner.
- **Also owns:** the privacy and CyberSeal-ready architecture (nothing persisted, in-memory processing, Swiss hosting plan) and its pitch slide.
- **Done when:** all 208 cantonal rows load, the test runner is green, and Zürich vs Neuchâtel gives different pneumococcal answers with sources.

### WP3: Booklet reader

- **Goal:** turn booklet photos into a confirmed `history[]` the rules engine can trust.
- **Inputs:** the five booklets (B1 to B5).
- **Builds first:** a hand-transcribed ground truth of all five booklets (also feeds the golden cases). Then: vision extraction per page (page heading, date, product, lot, stamp) with a confidence per field; brand-to-vaccine map; date normalisation ("3.4.15", "19/1/16"); checks for page/content mismatch (COVID on the flu page), duplicate lot numbers and unreadable entries (become `info_missing`, never guessed); the confirm screen data (field, image crop, confidence). Images stay in memory and are discarded.
- **Done when:** field accuracy is measured against the ground truth for all five booklets, and every low-confidence field is flagged for confirmation.

### WP4: Interface, patient explainer and pitch

- **Goal:** a pharmacist gets a clear answer in under 30 seconds, and the patient understands why.
- **Builds:** pharmacy setup screen (canton); counter flow that asks only the questions that can still change an answer, hard stops first; booklet upload and confirm screen; result card (traffic light per vaccine, allowed here or doctor needed, covered or not, one-line why); "Show calculation" and source panel; DE/FR toggle using fixed templates (EN/IT as a bonus); patient "Why?" screen in plain language; QR code with a calendar reminder for the next dose; "clear session" button; visible answer timer.
- **Also owns:** pitch deck and the demo script (three live cases: GSK example, B2 Rochat booklet in French, a doctor-needed case).
- **Done when:** the three demo cases run end to end in both languages in under 30 seconds each.

### Milestones

- **H2:** contracts and golden-case list agreed.
- **H10:** first end-to-end slice: influenza only, typed input, one canton, answer on screen with a source.
- **H20:** core six vaccines, booklet reader feeding real history, DE and FR.
- **H24:** feature freeze. Only fixes and golden-case failures after this.
- **H30:** pitch rehearsal on the live demo, then one more fix round.

### Dependencies to watch

- WP4 can start on mocked VaccineAnswer JSON at H2; it never waits for WP1.
- WP2's GR "follow-up only" logic needs WP3's history; use hand-typed history until WP3 lands.
- WP1 and WP2 must agree on vaccine names: use the cantonal table's eight names as the single list.
