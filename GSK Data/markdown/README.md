# GSK data pack: Markdown versions

Readable, searchable Markdown copies of the PDFs in `GSK Data/`. They are meant for reading, grepping and feeding into the assistant. **The PDFs stay the authoritative source.** If a Markdown file and its PDF disagree, the PDF wins.

Each file starts with a source header. Every page begins with a `<!-- page N -->` marker, so a recommendation can cite the document *and* the page, as the case rules require.

## Which document answers what

| Question the assistant must answer | Look in | File |
|---|---|---|
| What is the case, which 8 vaccines, what are the rules? | GSK data pack README | [00_README.md](00_README.md) |
| **Who should** get which vaccine, when, how many doses? | Swiss vaccination plan 2026 (BAG/EKIF), 50 pp | [BAG_Schweizerischer_Impfplan_2026_DE.md](BAG_Schweizerischer_Impfplan_2026_DE.md) |
| **Does basic insurance (OKP) pay**, for which indications and schedules, from 1.1.2027? | KLV Art. 12a reference document | [BAG_KLV_Art12a_Referenzdokument_Impfungen_2027-01-01.md](BAG_KLV_Art12a_Referenzdokument_Impfungen_2027-01-01.md) |
| When does a pharmacist need a **medical order**, and why? (age ≥ 16, immunodeficiency, unknown vaccination status, pregnancy, live vaccines, post-exposure) | BAG commentary on the KLV changes, §2.1 | [BAG_Kommentar_KLV_Aenderungen_2026-07-01_2027-01-01.md](BAG_Kommentar_KLV_Aenderungen_2026-07-01_2027-01-01.md) |
| RSV specifics: infants, pregnancy, adults (all ≥ 75, high risk ≥ 65, very high risk ≥ 18), and cost coverage | BAG Bulletin, RSV update 2026 | [BAG_Bulletin_2026_RSV_Impfempfehlung.md](BAG_Bulletin_2026_RSV_Impfempfehlung.md) |
| **May a pharmacy in canton X** give vaccine Y? | pharmaSuisse overview (11.11.2026) | [pharmaSuisse_Erlaubte_Impfungen_Apotheke_Kantone_2026-11-11.md](pharmaSuisse_Erlaubte_Impfungen_Apotheke_Kantone_2026-11-11.md) |

## Things to know before building on these

- **Canton rules: use `02_Cantonal_table.xlsx` first.** It was frozen on 2 Dec 2026 and follows the cantonal texts where they differ from pharmaSuisse. Treat the pharmaSuisse table here as a cross-check.
- **The pharmaSuisse table was read from cell colours.** The PDF marks allowed/not allowed only with green/red fills. The converter samples those colours, and I spot-checked AG, GL, GR, TI, VD and ZH against the rendered page.
- **What's lost:** figures (for example, the RSV algorithm in the bulletin and in Impfplan Abb. 1), the colour shading in Impfplan Tabelle 1 (which marks combination vaccines), and some header layout in wide tables. Open the PDF page when a table looks garbled.
- **All documents are in German** except the pack README. Two of the booklets are in French.
- **`04_Sources_metadata.xlsx` is missing.** The pack README mentions it, but it isn't in our copy of the pack.
- **Keep it internal.** The pack is for the team only, so don't paste these files into public tools or public repos.

## Regenerating

```bash
pip install pymupdf4llm
python scripts/pdf_to_markdown.py
```
