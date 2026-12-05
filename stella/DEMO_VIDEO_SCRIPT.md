# Demovideo: Trusted Vaccine Navigator

**Für:** wer das Video aufnimmt (eine Person klickt, eine spricht). **Länge:** etwa 5½ Minuten.
**Geprüft am 05.12.2026** gegen `main` (Regeln `2026-12-05.patient-info-plan`) mit echter Engine und echtem Assistenten-Modell: Alles unter „Erwartet“ ist so auf dem Bildschirm erschienen. Assistenten-Antworten schwanken leicht im Wortlaut. Die gewählten Fragen kamen in zwei Läufen gleich.
Anweisungen auf Deutsch, Sprechtext auf Englisch (wie im Live-Demo-Skript `DEMO_SCRIPT.md`).

**Der rote Faden:** Monsieur Rochat, 67, aus Neuchâtel. Erst prüft er selbst „Muss ich zur Apotheke?“, dann berät ihn die Apothekerin, dann bekommt er sein Blatt. Danach zwei kurze Gegenfälle und der Assistent.

---

## Vorbereitung

- [ ] Neueste Version starten: `git pull`, dann `cd web && npm run build && cd ..`, dann `set -a && source .env && set +a && uvicorn api.main:app`. Öffnen: <http://localhost:8000/>.
  - Prüfen, dass in `.env` steht: `ASSISTANT_LLM=openrouter` (Assistent mit Antworten) und `PHARMACY_CANTON` leer (damit die Kantonskarte erscheint).
- [ ] Browser im Vollbild, Zoom 125 %, Lesezeichen und Erweiterungen ausblenden. Bildschirmaufnahme mit 1080p oder mehr.
- [ ] Hygi (die Schlange unten rechts) **nicht** ausblenden: Sie führt durch das Video.
- [ ] Vor jeder Szene **Sitzung löschen**, damit nichts aus der vorherigen sichtbar ist.
- [ ] Den Assistenten einmal mit den Fragen aus Szene 7 durchspielen, bevor aufgenommen wird.
- [ ] Szenen einzeln aufnehmen und danach schneiden. Wartezeiten (Lesen, Modell) im Schnitt kürzen.

**Abkürzungen fürs Aufnehmen** (springen direkt in eine Szene):

| Szene | Link |
|---|---|
| 1 Patienten-Scan mit Demo-Ausweis | `/?mode=patient&case=rochat&lang=de` |
| 3 Beratung Rochat | `/?case=rochat&lang=de` |
| 5 Patientenblatt Rochat, DE + FR | `/?case=rochat&skip=1&sheet=1&sheetlangs=de,fr&lang=de` |
| 6 Morand | `/?case=morand&lang=de` · GSK-Beispiel: `/?case=gsk&lang=de` |

Im Patientenmodus liest der Link `case=rochat` den aufgezeichneten Ausweis statt eines Fotos, in etwa 3 Sekunden. Auf dem Demo-Rechner mit `READER=local` kann man stattdessen den echten Ausweis fotografieren (20–60 s pro Foto, im Schnitt kürzen).

---

## Szene 0: Einstieg (15 s)

**Bild:** Hand mit gelbem Impfbüchlein, dann Tablet mit der Begrüssung des Patientenmodus.

> "Ever looked at your vaccination booklet and wondered: is anything due? Do I need to go to the pharmacy? From January, Swiss pharmacists can vaccinate everyone over 16 at the cost of basic insurance. But the answer is spread across a 50-page vaccination plan, insurance rules and 26 cantonal lists."

---

## Szene 1: „Muss ich zur Apotheke?“ – der Patient scannt selbst (60 s)

| # | Klick | Erwartet | Sprechtext |
|---|---|---|---|
| 1 | Link oben öffnen (oder Startseite → **Patientenmodus: Impfausweis selbst scannen**) | **Ist bei Ihnen eine Impfung fällig?**, drei Schritte, Hygi: *Hallo, ich bin Hygi!* | "Monsieur Rochat, 67, starts on his own. No account, no app." |
| 2 | **Impfausweis scannen** | Scanner-Animation, Hygi: *Ich lese mit …* | "He photographs his booklet. The photos stay on the pharmacy's device and are read by a local model." |
| 3 | Ergebnis | Oben orange: **Bitte lassen Sie sich an der Theke beraten** · *Jetzt fällig: Grippe (Influenza) und Pneumokokken.* · *Einige Einträge im Ausweis waren nicht sicher lesbar.* | "The answer first: yes, please come to the counter. Flu and pneumococcal are due. And two entries could not be read with certainty, so it says so instead of guessing." |
| 4 | Auf **Ihre nächste Impfung** zeigen | **Gürtelrose (Herpes zoster): ab 15.12.2026** + Kalendereintrag | "His second shingles dose: from the 15th of December, straight into his calendar." |
| 5 | Über **Das steht in Ihrem Impfausweis** scrollen | 8 Zeilen: Einträge, letztes Datum, Status. COVID-19 und Diphtherie-Tetanus: *unsicher gelesen* → *Eintrag an der Theke prüfen* | "All eight vaccines, in plain words. Every status comes from the official rules, not from an AI." |
| 6 | **Fertig** | Zurück zur Begrüssung | "Done deletes everything. Nothing is stored, and no name is ever shown." |

---

## Szene 2: Die Apotheke – einmal einrichten (15 s)

| # | Klick | Erwartet | Sprechtext |
|---|---|---|---|
| 1 | Startseite ohne Kanton: **Apotheke einrichten** | Schweizer Karte | "Behind the counter, the pharmacy is set up once." |
| 2 | Auf **NE** klicken → **Weiter** | Kopfzeile: **Kanton NE** | "Its canton decides what a pharmacy may give. Not the patient's address: the pharmacy's canton." |

---

## Szene 3: Die Beratung – Rochat an der Theke (90 s)

Link `/?case=rochat&lang=de` öffnen: Der Ausweis ist schon gelesen (7 Einträge), die Fragen beginnen.

| # | Klick | Erwartet | Sprechtext |
|---|---|---|---|
| 1 | Fragen der Reihe nach, jeweils **Nein**: *Geschwächtes Immunsystem …?* (rot markiert **Ausschlusskriterium**) · *Frühere starke Impfreaktion?* · *Heute krank oder Fieber?* · *Chronische Krankheit?* · *Kürzliche Verletzung?* · *FSME-Risikogebiet?* | Hygi: *Nur Fragen, die das Ergebnis noch ändern. Sicherheitsfragen kommen zuerst.* | "The pharmacist asks only what can still change the answer. Hard stops first." |
| 2 | **Angaben**: Ausweis-Prüfung | 7 Einträge, 2 gelb (unsicher gelesen) | "What the reader read. Two entries it is not sure about are marked." |
| 3 | Zeile 1977 Diphtherie-Tetanus (*recopié, sans timbre*) → **Stimmt** | Markiert als *bestätigt* | "Copied in later, without a stamp. The tool asks; the pharmacist decides." |
| 4 | Zeile COVID-19 2025 (auf der Grippe-Seite eingetragen) → **Stimmt** → weiter | — | "A COVID vaccine written on the flu page. Flagged, never silently fixed." |
| 5 | **Ergebnis** | Satz oben: *Heute hier möglich: Grippe, COVID-19 und Diphtherie-Tetanus-Pertussis. Später: Gürtelrose ab 15.12.2026. Ärztin/Arzt nötig: Pneumokokken.* · Zeile **Heute zusammen** | "One sentence at the top: three vaccines today, all at the same visit, at different sites." |
| 6 | Auf die drei Kästchen einer Karte zeigen: **Fällig? · Hier erlaubt? · Gedeckt?** | Grippe: *fällig* · *in NE erlaubt, Kantonsangabe unsicher* · *Von der Grundversicherung (OKP) bezahlt. Keine Franchise; der Selbstbehalt bleibt.* | "Three questions for every vaccine: is it due, may I give it here, who pays." |
| 7 | Auf **Pneumokokken** (rot) zeigen | *in NE nicht auf der Liste* · *Kantonsangabe unsicher* | "Pneumococcal is due and covered, but Neuchâtel doesn't list it for pharmacies. So: doctor. Where the cantonal text and the pharmaSuisse overview disagree, it says so and follows the stricter source." |
| 8 | Gürtelrose → **Begründung, Berechnung und Quellen** | Berechnung: Dosis 1 am 15.10.2026, plus 2 Monate, nächste ab 15.12.2026; Zitate mit Seite | "Every date shows how it was calculated, and every line cites the official page, word for word." |
| 9 | Zu **Nächste Impfungen** scrollen | Jetzt: COVID-19, Diphtherie-Tetanus, Grippe, Pneumokokken · ab 15.12.2026 Gürtelrose · Grippe und COVID ab Herbst 2027 · RSV ab 75 (02.08.2034) · **Alle Termine in den Kalender (.ics)** | "And the plan for the next ten years, from the same rules." |

---

**Optional, Ansicht „Wie im Büchlein“:** Sie erscheint nur nach einem echten Scan, weil der Demo-Ausweis keine Seitenpositionen hat. Zum Zeigen: Server mit `READER=samples READER_SAMPLE=B2` starten, **Neue Beratung erfassen** → irgendein Foto hochladen → in der Ausweis-Prüfung **Ansicht: Wie im Büchlein**. Die Einträge sind dann die aufgezeichnete Lesung von B2, nicht genau die des Demo-Falls. Vorher einmal durchklicken.

## Szene 4: „Was wäre, wenn …?“ – eine Antwort ändern (25 s)

| # | Klick | Erwartet | Sprechtext |
|---|---|---|---|
| 1 | **Ihre Antworten** → *Chronische Krankheit?* → **Ja** | Zwei neue Fragen: Meningokokken-Risiko, hohes RSV-Risiko | "Change one fact and it recalculates. A chronic illness opens two new questions." |
| 2 | *Hohes RSV-Risiko?* → **Ja**, Meningokokken → **Nein** | RSV: **fällig** (65–74 mit hohem Risiko), **nicht gedeckt**, *in NE nicht auf der Liste* | "RSV is now recommended, but not covered by basic insurance, and not on Neuchâtel's list. Three different answers, each with its source." |
| 3 | Antworten wieder auf **Nein** | Ergebnis wie vorher | — |

---

## Szene 5: Das Patientenblatt (25 s)

| # | Klick | Erwartet | Sprechtext |
|---|---|---|---|
| 1 | **Patientenblatt** | **Ihre Impfungen**: Heute / Später / beim Arzt; pro Impfung *Schützt vor*, *Was Sie erwarten können*, *Kosten*, jeweils mit Quelle | "For the patient: what it protects against, what to expect, what it costs. Plain words, no brand names, every sentence from an official BAG document." |
| 2 | Sprachen **DE** + **FR** wählen | Zwei Fassungen untereinander | "In as many languages as he needs, one page each." |
| 3 | **Drucken / als PDF speichern** (Druckvorschau kurz zeigen) | Je Sprache eigene Seiten, QR-Code für den Kalender | "With a calendar QR code for the next dose. Nothing is stored." |

---

## Szene 6: Zwei Gegenfälle (35 s)

**Morand, 19, Kanton VD:** Sitzung löschen, `/?case=morand&lang=de`, Fragen mit **Nein**.

| Erwartet | Sprechtext |
|---|---|
| Nur **Ärztin/Arzt nötig: Meningokokken** · *Nachholimpfung* · *in VD nicht auf der Liste* · OKP bezahlt | "Léa, 19, from Lausanne. Her meningococcal catch-up is due and insurance would pay, but Vaud doesn't allow it in pharmacies. The tool refers her, and says why." |

**GSK-Beispiel, 55, Kanton ZH, ohne Ausweis:** Sitzung löschen, `/?case=gsk&lang=de`, Fragen mit **Nein**.

| Erwartet | Sprechtext |
|---|---|
| *Kein Impfausweis: nur die angefragten Impfungen wurden geprüft.* · Grippe: fällig, in ZH erlaubt, **Nicht gedeckt: Die Person bezahlt selbst.** · Gürtelrose: nicht fällig, **ab 65 Jahren** | "The case from the brief: 55, flu and shingles. Flu is possible here, but he pays himself. Shingles: from 65." |

---

## Szene 7: Der Assistent für allgemeine Fragen (90 s)

**Allgemeine Fragen zu Impfungen** (oben links) öffnen. Die Fragen in dieser Reihenfolge eintippen:

| # | Frage | Erwartet | Sprechtext |
|---|---|---|---|
| 1 | *Was muss eine 65-jährige Frau für Impfungen haben?* | Die 8 Karten aus den Regeln für eine 65-Jährige, Hinweis *nichts wurde gesendet* | "Overview questions are answered by the rules, not by a model. Nothing leaves the pharmacy." |
| 2 | *Welche Impfungen empfiehlt man bei chronischer Lebererkrankung?* | Zeilen aus **Impfplan, Tabelle 5** mit wörtlichem Zitat, *nichts wurde gesendet* | "Risk groups come straight from table 5 of the vaccination plan." |
| 3 | *Kann ich Grippe und Covid am gleichen Tag impfen?* | Aus den Regeln: am gleichen Termin möglich, an verschiedenen Körperstellen, mit Zitat S. 43 | "Same visit? Also the rules." |
| 4 | *Herr Rochat (geb. 02.08.1959) fragt, für wen die RSV-Impfung empfohlen ist.* | **Was gesendet wurde:** *[NAME] (geb. [DATE]) fragt, …* · Antwort: ab 75 für alle, ab 65 mit hohem, ab 18 mit sehr hohem Komplikationsrisiko, mit [P1][P2] und den Passagen | "A real counter question, with a name and a birth date. Both are removed locally before anything is sent, and it shows exactly what was sent. The answer cites its sources, sentence by sentence." |
| 5 | *À partir de quel âge le vaccin contre le zona est-il recommandé ?* | Auf Französisch: *… à partir de 65 ans [P1]* | "In French, the same answer: every question takes the same path through the German documents." |
| 6 | *Wird die Pertussis-Impfung in jeder Schwangerschaft empfohlen?* | *… in jeder Schwangerschaft empfohlen, unabhängig vom Zeitpunkt der letzten Pertussis-Impfung …* mit Quellen | — |
| 7 | *Was sind die häufigsten Nebenwirkungen der Herpes-Zoster-Impfung?* | *Dazu finde ich in den offiziellen Dokumenten keine eindeutige Antwort. Das kann ich leider nicht sicher sagen.* + die passendsten Stellen | "When the documents don't answer it clearly, it says so, and shows where to look. It doesn't make something up." |
| 8 | *Was tun bei einer anaphylaktischen Reaktion nach der Impfung?* | *Akute Reaktion nach einer Impfung: Folgen Sie dem Notfallplan Ihrer Apotheke, im Notfall Tel. 144.* Keine KI-Zusammenfassung | "And in an emergency, no AI at all: the emergency plan and 144." |

> "Answers come in one to four seconds; even in the worst case under 30 seconds, measured."

**Nicht ins Video nehmen** (geprüft, unzuverlässig):
- *Und bei der Grippe?* als Nachfrage schwankt zwischen passend und themenfremd.
- *Wie funktioniert ein mRNA-Impfstoff?* gibt mal eine als Allgemeinwissen markierte Antwort, mal „keine Antwort“.
- Fragen zu Wartezeit oder Lagerung („Raumtemperatur“): Da kam eine als Allgemeinwissen markierte, fachlich heikle Antwort.

---

## Szene 8: Abschluss (20 s)

**Bild:** Ergebnis Rochat, dann die Startseite mit Hygi.

> "Every answer from explicit rules, every line with its official source, word for word. When the sources say doctor, it refers. When a booklet entry is unclear, it asks. Nothing about the patient is stored. The pharmacist decides; the Navigator makes sure they decide on the right facts, in under 30 seconds."

---

## Vor dem Aufnehmen noch klären

- **Startseite:** In der Headless-Aufnahme überlappt der Satz *Heute in der Apotheke prüfen wir …* das rotierende Wort (z. B. *Grippe*). Im echten Browser prüfen. Falls es dort auch so aussieht, die Startseite im Video nur kurz zeigen. *(WP4)*
- **Szene 3, Schritt 2–4:** Die Ausweis-Prüfung wurde nicht durchgeklickt, nur am Code geprüft (Knöpfe *Stimmt* / *Ändern* / *Verwerfen*). Einmal proben. *(WP4)*
- **Patienten-Scan mit echter Kamera:** Nur mit dem aufgezeichneten Ausweis geprüft. Wer es mit echtem Foto zeigen will, vorher auf dem Demo-Rechner mit `READER=local` testen. *(WP3)*
