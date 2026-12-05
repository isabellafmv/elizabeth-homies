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


def main(pack: Path) -> None:
    wb = openpyxl.load_workbook(pack / "04_Sources_metadata.xlsx", data_only=True)
    ws = wb["Sources"]
    rows = list(ws.iter_rows(values_only=True))
    header = rows[0]
    docs = {}
    for r in rows[1:]:
        meta = dict(zip(header, r))
        if not meta.get("ID") or not str(meta["ID"]).startswith("D"):
            continue
        pages = pdf_pages(pack / meta["Folder"] / meta["File name"])
        docs[meta["ID"]] = {
            "doc_id": meta["ID"],
            "title": meta["Title"],
            "publisher": meta["Publisher / author"],
            "version": str(meta["Date / version"]),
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
