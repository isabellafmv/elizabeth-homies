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


# Used only when 04_Sources_metadata.xlsx is missing from the pack (it is missing
# from our copy). File names only: title, version and URL stay empty rather than
# being made up. Folder is searched in both known layouts.
FALLBACK = {
    "D01": "BAG_Schweizerischer_Impfplan_2026_DE.pdf",
    "D02": "BAG_KLV_Art12a_Referenzdokument_Impfungen_2027-01-01.pdf",
    "D03": "BAG_Kommentar_KLV_Aenderungen_2026-07-01_2027-01-01.pdf",
    "D04": "pharmaSuisse_Erlaubte_Impfungen_Apotheke_Kantone_2026-11-11.pdf",
    "D05": "BAG_Bulletin_2026_RSV_Impfempfehlung.pdf",
}


def metadata(pack: Path) -> list[dict]:
    xlsx = pack / "04_Sources_metadata.xlsx"
    if xlsx.exists():
        rows = list(openpyxl.load_workbook(xlsx, data_only=True)["Sources"].iter_rows(values_only=True))
        return [dict(zip(rows[0], r)) for r in rows[1:]]
    print(f"warning: {xlsx.name} not found; using file names only (no title/version/URL)")
    out = []
    for doc_id, name in FALLBACK.items():
        folder = next((f for f in ("01_Official_documents", "Official Docs") if (pack / f / name).exists()), None)
        if folder is None:
            raise FileNotFoundError(f"{doc_id}: {name} not found in {pack}")
        out.append({"ID": doc_id, "Folder": folder, "File name": name, "Title": None,
                    "Publisher / author": None, "Date / version": None, "Source URL": None})
    return out


def main(pack: Path) -> None:
    docs = {}
    for meta in metadata(pack):
        if not meta.get("ID") or not str(meta["ID"]).startswith("D"):
            continue
        pdf_path = pack / meta["Folder"] / meta["File name"]
        pages = []
        # pdftotext (poppler) keeps the reading order of two-column pages, which
        # quotes depend on; pdfplumber interleaves the columns.
        for i in range(1, len(PdfReader(pdf_path).pages) + 1):
            out = subprocess.run(
                ["pdftotext", "-f", str(i), "-l", str(i), "-enc", "UTF-8", str(pdf_path), "-"],
                capture_output=True, text=True, check=True,
            ).stdout
            pages.append({"page": i, "text": norm(out)})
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
