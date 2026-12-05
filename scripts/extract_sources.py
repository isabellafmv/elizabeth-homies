"""Extract the official PDFs to text per page, plus metadata, for citations.

Usage: python scripts/extract_sources.py <path-to-GSK_Data_Pack> [OUT_DIR]
Needs poppler's `pdftotext` on PATH (brew install poppler / apt install poppler-utils).
Writes OUT_DIR/sources.json (default data/generated; gitignored: derived from the data pack).
scripts/update_data.py calls build() with data/staging instead.

The metadata is the pack's 04_Sources_metadata.xlsx plus sources/extra/sources_extra.yaml
(official public documents added for the patient information, P01…; PDFs next to the YAML).
Which rows of the metadata are documents: every row whose file is a PDF,
except the cantonal table (T…) and the booklets (B…). A new row is a new doc id.
Which are public (searchable, may go to a model): column 'Public' (yes/no) if the
sheet has it, otherwise the D-prefix rule (D = official document). T and B never.
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import openpyxl
import yaml
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.config import GENERATED  # noqa: E402
from sources.store import NEVER_PUBLIC  # noqa: E402

OUT = GENERATED / "sources.json"
EXTRA = ROOT / "sources" / "extra" / "sources_extra.yaml"  # official documents added to the pack
YES, NO = {"yes", "ja", "oui", "true", "1", "x"}, {"no", "nein", "non", "false", "0"}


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


def extra_rows(path: Path | None = None) -> list[dict]:
    """Rows of sources/extra/sources_extra.yaml: official public documents added to the
    pack's metadata (patient information, P01…). Same columns as the sheet; their PDFs sit
    next to the YAML, so 'Folder' is that absolute folder and 'Extra' marks the row."""
    path = path or EXTRA
    if not path.exists():
        return []
    rows = (yaml.safe_load(path.read_text()) or {}).get("rows") or []
    return [{**r, "ID": str(r["ID"]), "Folder": str(path.parent), "Extra": True} for r in rows]


def metadata(pack: Path) -> list[dict]:
    """The pack's 04_Sources_metadata.xlsx rows, then the extra rows (sources_extra.yaml).
    An extra row may not reuse an ID of the pack."""
    rows = _pack_metadata(pack)
    ids = {str(r.get("ID")) for r in rows}
    extra = extra_rows()
    clash = sorted(r["ID"] for r in extra if r["ID"] in ids)
    if clash:
        raise ValueError(f"sources_extra.yaml reuses IDs of the pack's metadata: {clash}")
    return rows + extra


def _pack_metadata(pack: Path) -> list[dict]:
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


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def public_flag(meta: dict) -> bool:
    doc_id = str(meta["ID"])
    if doc_id.startswith(NEVER_PUBLIC):
        return False
    col = next((k for k in meta if k and str(k).strip().lower() == "public"), None)
    raw = str(meta.get(col) or "").strip().lower() if col else ""
    if not raw:
        return doc_id.startswith("D")
    if raw in YES:
        return True
    if raw in NO:
        return False
    raise ValueError(f"{doc_id}: Public must be yes or no, not {meta[col]!r}")


def document_rows(rows: list[dict]) -> list[dict]:
    """Rows of the metadata that are PDF documents (not the table, not booklets, not links)."""
    return [m for m in rows if m.get("ID") and not str(m["ID"]).startswith(NEVER_PUBLIC)
            and str(m.get("File name") or "").lower().endswith(".pdf")]


def build(pack: Path, out_dir: Path, *, rows: list[dict] | None = None,
          files: dict[str, Path] | None = None, versions: dict[str, str] | None = None,
          previous: dict | None = None, extract=None, log=print) -> dict:
    """Write out_dir/sources.json and return it.

    rows: metadata rows (default: read from the pack). files: doc_id -> PDF to use
    instead of the pack's file (a new version). versions: doc_id -> version string
    overriding 'Date / version'. previous: the current sources.json; a document whose
    file has the same sha256 keeps its text from there instead of being re-extracted.
    """
    extract = extract or pdf_pages
    files, versions, previous = files or {}, versions or {}, previous or {}
    docs = {}
    for meta in document_rows(rows if rows is not None else metadata(pack)):
        doc_id = str(meta["ID"])
        path = Path(files.get(doc_id) or pack / meta["Folder"] / meta["File name"])
        digest = sha256(path)
        old = previous.get(doc_id) or {}
        if old.get("sha256") == digest:
            pages, how = old["pages"], "unchanged, text reused"
        else:
            pages, how = extract(path), "extracted"
        version = versions.get(doc_id) or (str(meta["Date / version"]) if meta.get("Date / version") else None)
        docs[doc_id] = {
            "doc_id": doc_id,
            "title": meta["Title"],
            "publisher": meta.get("Publisher / author"),
            "version": version,
            "url": meta.get("Source URL"),
            "file": meta["File name"],
            "public": public_flag(meta),
            "sha256": digest,
            "pages": pages,
        }
        log(f"{doc_id}: {len(pages)} pages ({how})")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "sources.json").write_text(json.dumps(docs, ensure_ascii=False, indent=1))
    log(f"wrote {out_dir / 'sources.json'}")
    return docs


def main(pack: Path, out_dir: Path = GENERATED) -> None:
    build(pack, out_dir)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else GENERATED)
