# elizabeth-homies

Our entry for the **GSK × START Hack League Zurich 2026** (4–6 December 2026), case *The Trusted Vaccine Navigator*.

## About

From **1 January 2027**, qualified pharmacists in Switzerland can give the vaccinations listed in Art. 12a KLV to people aged 16 and over, paid by basic health insurance (OKP) and without a medical order. Some cases still need a doctor's order, and each canton decides which vaccines its pharmacies may give. For a pharmacy team at the counter, that adds up to a lot of rules to check quickly and correctly.

We're building an assistant that helps the pharmacy team answer three questions for each person:

1. **What does this person need?** It reads the vaccination booklet and checks it against the Swiss vaccination plan to show which vaccines are due, using 5 December 2026 as "today".
2. **What may this pharmacy do in this canton?** It applies the cantonal rules and the federal rules that apply from 1 January 2027.
3. **When must they refer to a doctor?** For example: immunodeficiency, pregnancy, live vaccines, post-exposure cases or an unknown vaccination status.

It must cover these 8 vaccines: influenza, COVID-19, tick-borne encephalitis (FSME/TBE), herpes zoster, the diphtheria-tetanus-pertussis booster (± polio), pneumococcal, meningococcal and RSV. Other vaccines in the booklets are a bonus.

### Design principles

These come from the case rules.

- **Cite every recommendation.** Each answer points to the official document and page behind it.
- **Don't guess.** If a booklet entry can't be read with certainty, the assistant says so.
- **Support the pharmacist, don't replace them.** The assistant gives no medical advice, and the final decision stays with the pharmacist or doctor.
- **The official documents win.** If our logic or a model's answer disagrees with them, the documents are right.
- **Use fictional data only.** Never put real personal or health data into the tool.

## Data

The GSK data pack for the *Trusted Vaccine Navigator* case is in [`GSK Data/`](GSK%20Data/). For readable Markdown versions of the official PDFs, with page markers for citations, start at [`GSK Data/markdown/README.md`](GSK%20Data/markdown/README.md). The pack is team-internal, so don't share it outside this repo.

| Path | What it is |
|---|---|
| [`GSK Data/Official Docs/`](GSK%20Data/Official%20Docs/) | Source PDFs: the Swiss vaccination plan 2026, the KLV Art. 12a reference document, the BAG commentary on the KLV changes, the pharmaSuisse canton overview and the BAG RSV bulletin |
| [`GSK Data/markdown/`](GSK%20Data/markdown/) | Markdown versions of those PDFs, with `<!-- page N -->` markers |
| `GSK Data/02_Cantonal_table.xlsx` | 8 vaccines × 26 cantons: allowed in pharmacies, minimum age, conditions and source. Use this first for canton rules. |
| `GSK Data/03_Vaccination_booklets/` | Photos of 5 fictional booklets (B1–B5) from ZH, NE, BE, VS and VD. Two of them are in French. |
| `GSK Data/05_GSK_PRESENTATION.pptx` | GSK's case presentation |
| [`scripts/pdf_to_markdown.py`](scripts/pdf_to_markdown.py) | Regenerates the Markdown from the PDFs |

## For AI agents (Claude Code, Copilot, Cursor, …)

To save tokens, **read the Markdown versions in [`GSK Data/markdown/`](GSK%20Data/markdown/), not the PDFs.** A PDF loads as page images plus text, so it costs a lot more tokens than the same content as Markdown.

- Start with [`GSK Data/markdown/README.md`](GSK%20Data/markdown/README.md). It says which document answers which question, so you only open the one you need.
- Most files are small, but `BAG_Schweizerischer_Impfplan_2026_DE.md` is about 230 KB. Search it (`grep`) or read it in sections instead of loading it whole.
- Cite sources by file name and the `<!-- page N -->` marker above the passage. That page number matches the PDF.
- Open a PDF only to check a specific page: a garbled table, a figure (figures aren't in the Markdown), or a colour-coded cell.
- If you change or add a PDF, regenerate the Markdown with `python scripts/pdf_to_markdown.py` (needs `pip install pymupdf4llm`).

## Team

- Dominik Götz — _role_
- Isabella — _role_
- Lilly — _role_
- Stella Morger — _role_

Each of us works on our own branch (`Dominik`, `isabella`, `Lilly`, `stella`) and merges into `main`.

## Work packages

All four connect through one data contract: [`stella/CONTRACT.md`](stella/CONTRACT.md).

| WP | What it answers | README |
|---|---|---|
| WP1 Recommendations | What does this person need, and from when? | [WP1_RECOMMENDATIONS.md](WP1_RECOMMENDATIONS.md) |
| WP2 Pharmacy rules | May this pharmacy give it, who pays, when to refer? | [WP2_PHARMACY_RULES.md](WP2_PHARMACY_RULES.md) |
| WP3 Booklet reader | What's in the paper booklet, and what's uncertain? | [WP3_BOOKLET_READER.md](WP3_BOOKLET_READER.md) |
| WP4 Interface, patient explainer, pitch | How does the pharmacist get the answer in under 30 seconds? | [stella/navigator-ui/README.md](stella/navigator-ui/README.md) |

## Getting started

```bash
git clone https://github.com/isabellafmv/elizabeth-homies.git
cd elizabeth-homies
```

To regenerate the Markdown versions of the data pack (Python 3):

```bash
pip install pymupdf4llm
python scripts/pdf_to_markdown.py
```

_Add install and run instructions for the app once the stack is chosen._

## Tech stack

- **Data preparation:** Python with [pymupdf4llm](https://pypi.org/project/pymupdf4llm/) to convert the PDFs to Markdown
- **App:** _TBD_

## Demo

_Link to a demo, slides or screenshots._
