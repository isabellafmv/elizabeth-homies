# CLAUDE.md

This is a START Hack 2026 entry for the GSK **Trusted Vaccine Navigator** case: an assistant that helps Swiss pharmacy teams work out which vaccines a person needs, what a pharmacy in their canton may give from 1 Jan 2027, and when to refer to a doctor. Four teammates work in parallel, each on their own branch.

## Reading the GSK data: use the Markdown, not the PDFs

- **Read `GSK Data/markdown/*.md`, never the PDFs in `GSK Data/`.** A PDF costs far more tokens to load than its Markdown version.
- **Start at `GSK Data/markdown/README.md`.** It maps each question (who should be vaccinated, what OKP pays, when a medical order is needed, RSV, canton permissions) to the one file that answers it. Open only that file.
- **`BAG_Schweizerischer_Impfplan_2026_DE.md` is about 230 KB.** Grep it or read it in ranges, and never load it whole.
- **Cite as file + page.** Use the `<!-- page N -->` marker above the passage. It matches the PDF page.
- **Open a PDF only to check one page:** a figure (figures are not in the Markdown), a garbled table, or a colour-coded cell.
- **Canton permissions:** `GSK Data/02_Cantonal_table.xlsx` is the primary source (frozen 2 Dec 2026). The pharmaSuisse Markdown table is a cross-check.
- **If you change a PDF, regenerate:** `python scripts/pdf_to_markdown.py` (needs `pip install pymupdf4llm`).

## Case rules (from the GSK pack README)

- Use **5 December 2026** as "today" when working out what is due.
- **The official documents win.** If the code, the Markdown or a model's answer disagrees with them, follow the official document.
- **Every recommendation must cite its official source.**
- **No medical advice.** The tool supports the pharmacist, who makes the final decision.
- **Booklet entries:** if one can't be read with certainty, say so instead of guessing.
- **Keep the data pack internal.** Never upload it to public tools, repos or pages.
