# Design: Trusted Vaccine Navigator

How the interface looks and why. The code is in `web/` (WP4). The rules in
`CLAUDE.md` come first: the design never decides, never stores patient data and
never hides a source.

## Idea in one line

Artistic in the margins, calm where people read. The pharmacist at the counter
must get the answer in seconds. The art frames the content and never sits
behind it.

Inspiration: Hello Monday (big type, playful motion, the Google Kids Space
illustrations), Made by Six, Stripe (two-tone lead text, fine guide lines) and
React Bits for the small animations.

## The flow

Four steps, always visible in the step bar at the top:

1. **Angaben**: age, sex, wanted vaccines. Age and sex can come from the booklet.
2. **Impfausweis**: booklet entries, each with its read confidence. Uncertain
   entries are confirmed or rejected by the pharmacist.
3. **Fragen**: one question at a time, only for facts the rules still miss.
4. **Ergebnis**: one row per vaccine: status, may this pharmacy give it, OKP.
   A row opens to the reasons, the dose timeline and the verbatim sources.

Each step has its own soft page tint, and the tint flows to the next one when
the step changes.

| Step | Tint |
|---|---|
| Start | `#f4f2ee` |
| Angaben | `#eaeffc` |
| Impfausweis | `#fbf3df` |
| Fragen | `#fcebf0` |
| Ergebnis | `#e7f4ec` |

## Hygi, the guide

A small green snake, a nod to the pharmacy snake. It sits at the bottom right
and walks the pharmacist through the four steps.

- Head round at the top with a soft point at the chin; big eyes behind round
  glasses, pink cheeks, a small smile.
- Sits on a round coil: one continuous snake from the tail round the back of the
  coil, round the front and up the neck. What lies behind is darker, what lies in
  front is light, with a soft gradient between, so the body reads at a glance.
  The neck rises straight into the head; the tail comes out behind the neck and
  ends round.
- A light, elongated spot on the chest, under the head: it follows the body and
  tapers to a round tip, like the tail.
- Hops on every step, tilts its head towards its hint, blinks now and then.
  Happy eyes on the result.
- The hint bubble sits above Hygi and names the step. "ausblenden" makes Hygi
  small; it then only peeks out at the bottom.
- **Hygi never covers content.** The hint and Hygi share one narrow column at
  the right. Where the screen margin is too small, the page keeps that column
  free.
- Pure UI: Hygi never shows a verdict, and nothing about it is stored.

Code: `web/src/components/Companion.tsx`.

## General questions about vaccines

A button at the top left, above the step bar, with Hygi's face: **"Allgemeine
Fragen zu Impfungen"** (fr: "Questions générales sur les vaccins", en: "General
questions about vaccines", it: "Domande generali sui vaccini").

- It opens the counter assistant (`docs/counter-assistant.md`). The answer is
  verbatim passages from the official documents, each with its source.
- Patient details are removed before anything is sent, and the pharmacist sees
  a preview first.
- Questions the rules decide (is it due, may this pharmacy give it, does OKP pay)
  are not sent: the assistant points to the result card instead. No language
  model decides anything.

## Colour

| Use | Colour |
|---|---|
| Paper | `#f3f2ee` |
| Ink | `#141413` |
| Accent (buttons, links, current step) | `#1d3fd6` |
| Status: possible here today | `#237a48` |
| Status: possible with a note / later | `#a86400` |
| Status: doctor needed | `#b4261b` |
| Status: nothing to do | `#9a978d` |
| Art: blobs | blue, pink, yellow pastels |

The colour blobs (blurred gradients in blue, pink and yellow) appear on the start
page next to the headline, and on every following page in the right margin,
behind the white cards. They move to a new place with each step. They are never
under text. On the result, the patient view and the patient sheet they are only
blue and paler: there, colour means status.

The start page shows only the headline and "Neue Beratung erfassen"; the demo
cases are not listed there (they still open by link, e.g. `?case=morand`, for the pitch).

The wordmark "Vaccine Navigator" at the top left leads back to the start page.
Like "Sitzung löschen", it ends the consultation: nothing about the patient stays.

## Type

- **Instrument Serif** for big headings only: the rotating vaccine name on the
  start page and every page title (Neue Beratung, Impfausweis prüfen, the
  questions, Ergebnis, the patient sheet, the question panel).
- **IBM Plex Sans** for everything you read, figures aligned (tabular).
- **IBM Plex Mono** only where figures must stand in a column: the dates in the
  booklet table, the years on the timeline axis.
- All fonts are bundled locally: the app works offline and loads nothing from
  third parties.

## Motion

- Screens glide in from the side and come into focus, their parts one after
  another (gsap, `Transition.tsx`).
- Counters count up, the result rows arrive one by one (React Bits).
- Nothing moves in the content while someone reads.
- With "reduce motion" switched on in the system, the animations stop.

## Science, lightly

- The dose timeline in each result row: booklet doses, today and the next date,
  drawn only from what is already on screen. It shows the answer; it never
  computes one.
- Source tags (`document · page`) under every verbatim quote.
- A small confidence gauge for each booklet entry.

## Files

| What | Where |
|---|---|
| Styles | `web/src/index.css` |
| Hygi | `web/src/components/Companion.tsx` |
| Step bar | `web/src/components/StepBar.tsx` |
| Screen transitions | `web/src/components/Transition.tsx` |
| Start page, blobs | `web/src/components/StartScreens.tsx` |
| Header, wordmark to the start page | `web/src/components/Header.tsx` |
| Result rows, timeline, sources | `web/src/components/ResultCard.tsx` |
| Animations from React Bits | `web/src/components/reactbits/` (MIT + Commons Clause) |
| Texts (de, fr, en, it) | `web/src/i18n/` |

## Try it

```bash
cd web && npm run dev:mock   # no API needed; open http://localhost:5173
```
