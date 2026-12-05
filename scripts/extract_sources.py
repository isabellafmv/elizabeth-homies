"""Extract the official PDFs to text per page, plus metadata, for citations.

Usage: python scripts/extract_sources.py <path-to-GSK_Data_Pack>
Needs poppler's `pdftotext` on PATH (brew install poppler / apt install poppler-utils).
Writes data/generated/sources.json  (gitignored: derived from the data pack)
"""
import json
import re
import sys
from pathlib import Path

import subprocess

import openpyxl
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "generated" / "sources.json"


def norm(text: str) -> str:
    """Normalise whitespace and soft hyphens so quotes can be matched reliably."""
    text = text.replace("­", "").replace("-\n", "")
    return re.sub(r"\s+", " ", text).strip()


def pdf_pages(pdf_path: Path) -> list[dict]:
    """Text per page. Also used by scripts/check_updates.py, so a new version of a
    document is extracted exactly like the old one."""
    pages = []
    # pdftotext (poppler) keeps the reading order of two-column pages, which
    # quotes depend on; pdfplumber interleaves the columns.
    for i in range(1, len(PdfReader(pdf_path).pages) + 1):
        out = subprocess.run(
            ["pdftotext", "-f", str(i), "-l", str(i), "-enc", "UTF-8", str(pdf_path), "-"],
            capture_output=True, text=True, check=True,
        ).stdout
        pages.append({"page": i, "text": norm(out)})
    return pages


# Used only when 04_Sources_metadata.xlsx is missing from the pack (it is missing
# from some copies). Values copied from that sheet (as recorded in the demo
# fixtures built from the full pack), never made up. Folder is searched in both
# known layouts.
FALLBACK = {
    "D01": ("BAG_Schweizerischer_Impfplan_2026_DE.pdf",
            "Schweizerischer Impfplan 2026", "Stand Februar 2026",
            "https://www.bag.admin.ch/dam/de/sd-web/Oj0BSN-w-Ggs/Schweizerischer%20Impfplan_2026_DE_Web_final%20(3).pdf"),
    "D02": ("BAG_KLV_Art12a_Referenzdokument_Impfungen_2027-01-01.pdf",
            "Referenzdokument Prophylaktische Impfungen (KLV Art. 12a)",
            "Version of 01.01.2027 (replaces version of 01.07.2026)",
            "https://www.bag.admin.ch/dam/de/sd-web/i47oc0NkmKhD/KLV_Art.%2012a_Referenzdokument%20Prophylaktische%20Impfungen%20vom%201.%20Januar%202027.pdf"),
    "D03": ("BAG_Kommentar_KLV_Aenderungen_2026-07-01_2027-01-01.pdf",
            "Kommentar zu den Änderungen der KLV vom 9. Juni 2026 per 1. Juli 2026 und 1. Januar 2027 (AS 2026 336)",
            "Amendment of 09.06.2026, published 24.06.2026",
            "https://www.bag.admin.ch/dam/it/sd-web/hB7uwEMylr2J/Kommentar%20zu%20den%20%C3%84nderungen%20der%20KLV%20per%201.7.2026%20und%201.1.2027.pdf"),
    "D04": ("pharmaSuisse_Erlaubte_Impfungen_Apotheke_Kantone_2026-11-11.pdf",
            "Erlaubte Impfungen in der Apotheke nach Kantonen", "Stand 11.11.2026",
            "https://pharmasuisse.org/system/files/media/documents/2026-11/261111_Erlaubte%20Impfungen%20in%20der%20Apotheke%20nach%20Kantonen.pdf"),
    "D05": ("BAG_Bulletin_2026_RSV_Impfempfehlung.pdf",
            "Empfehlungen zur Impfung und Immunisierung gegen das Respiratorische Synzytial-Virus (RSV), Update 2026 (BAG Bulletin 2026, 1, 36–88)",
            "Published 29.09.2026", "https://www.bag.admin.ch/de/bag-bulletin-2026-1-36"),
}


def metadata(pack: Path) -> list[dict]:
    xlsx = pack / "04_Sources_metadata.xlsx"
    if xlsx.exists():
        rows = list(openpyxl.load_workbook(xlsx, data_only=True)["Sources"].iter_rows(values_only=True))
        return [dict(zip(rows[0], r)) for r in rows[1:]]
    print(f"warning: {xlsx.name} not found; using the copy of its values in FALLBACK")
    out = []
    for doc_id, (name, title, version, url) in FALLBACK.items():
        folder = next((f for f in ("01_Official_documents", "Official Docs") if (pack / f / name).exists()), None)
        if folder is None:
            raise FileNotFoundError(f"{doc_id}: {name} not found in {pack}")
        out.append({"ID": doc_id, "Folder": folder, "File name": name, "Title": title,
                    "Publisher / author": None, "Date / version": version, "Source URL": url})
    return out


def main(pack: Path) -> None:
    docs = {}
    for meta in metadata(pack):
        if not meta.get("ID") or not str(meta["ID"]).startswith("D"):
            continue
        pages = pdf_pages(pack / meta["Folder"] / meta["File name"])
        docs[meta["ID"]] = {
            "doc_id": meta["ID"],
            "title": meta["Title"],
            "publisher": meta["Publisher / author"],
            "version": str(meta["Date / version"]) if meta["Date / version"] else None,
            "url": meta["Source URL"],
            "file": meta["File name"],
            "pages": pages,
        }
        print(f"{meta['ID']}: {len(pages)} pages")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(docs, ensure_ascii=False, indent=1))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
