# elizabeth-homies

Hackathon project.

## About

_What this project does and the problem it solves._

## Data

The GSK data pack for the *Trusted Vaccine Navigator* case is in [`GSK Data/`](GSK%20Data/). For readable Markdown versions of the official PDFs, with page markers for citations, start at [`GSK Data/markdown/README.md`](GSK%20Data/markdown/README.md). The pack is team-internal, so don't share it outside this repo.

## For AI agents (Claude Code, Copilot, Cursor, …)

To save tokens, **read the Markdown versions in [`GSK Data/markdown/`](GSK%20Data/markdown/), not the PDFs.** A PDF loads as page images plus text, so it costs a lot more tokens than the same content as Markdown.

- Start with [`GSK Data/markdown/README.md`](GSK%20Data/markdown/README.md). It says which document answers which question, so you only open the one you need.
- Most files are small, but `BAG_Schweizerischer_Impfplan_2026_DE.md` is about 230 KB. Search it (`grep`) or read it in sections instead of loading it whole.
- Cite sources by file name and the `<!-- page N -->` marker above the passage. That page number matches the PDF.
- Open a PDF only to check a specific page: a garbled table, a figure (figures aren't in the Markdown), or a colour-coded cell.
- If you change or add a PDF, regenerate the Markdown with `python scripts/pdf_to_markdown.py` (needs `pip install pymupdf4llm`).

## Team

- _Name — role_

## Getting started

```bash
git clone https://github.com/isabellafmv/elizabeth-homies.git
cd elizabeth-homies
```

_Add install and run instructions here once the stack is chosen._

## Tech stack

_TBD_

## Demo

_Link to a demo, slides or screenshots._
