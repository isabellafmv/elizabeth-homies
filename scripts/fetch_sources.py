"""Has an official document changed at its source? Download, compare, report.

    python scripts/fetch_sources.py [PACK]          # or: make fetch

For every PUBLIC document row of 04_Sources_metadata.xlsx (sources.store.is_public:
the 'Public' column, or the D-prefix rule) it downloads the 'Source URL' into
data/downloads/, compares the sha256 with the pack's current file and prints which
changed, with the update command to run next (scripts/update_data.py --pdf).
Download only: nothing is uploaded, no patient data is involved, and the GSK-compiled
cantonal table (T01) and the booklets are never fetched. A URL that does not return a
PDF (e.g. a web page) is reported for a manual check.
Exit code: 0 nothing changed, 1 at least one document changed or could not be checked.
"""
from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.extract_sources import document_rows, metadata, public_flag  # noqa: E402

DOWNLOADS = ROOT / "data" / "downloads"
USER_AGENT = "vaccine-navigator-source-check/1.0"  # generic: no user or project details


def http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 (https URLs from the metadata)
        return r.read()


def check(pack: Path, out_dir: Path = DOWNLOADS, fetch=http_get, log=print) -> list[dict]:
    results = []
    for m in document_rows(metadata(pack)):
        doc_id, url = str(m["ID"]), str(m.get("Source URL") or "")
        if not public_flag(m):
            continue
        current = pack / m["Folder"] / m["File name"]
        r = {"doc_id": doc_id, "url": url, "status": "", "path": None}
        if not url.startswith("https://"):
            r["status"] = "no https source URL"
        else:
            try:
                data = fetch(url)
            except Exception as e:  # network, HTTP error: report, never guess
                r["status"] = f"download failed: {e}"
            else:
                if not data.startswith(b"%PDF"):
                    r["status"] = "not a PDF at that URL (web page?): check by hand"
                elif current.exists() and hashlib.sha256(data).hexdigest() == hashlib.sha256(current.read_bytes()).hexdigest():
                    r["status"] = "unchanged"
                else:
                    out_dir.mkdir(parents=True, exist_ok=True)
                    path = out_dir / m["File name"]
                    path.write_bytes(data)
                    r.update(status="CHANGED", path=path)
        results.append(r)
        log(f"{doc_id}: {r['status']}")
    changed = [r for r in results if r["status"] == "CHANGED"]
    if changed:
        pdfs = " ".join(f"--pdf {r['doc_id']}={r['path']}" for r in changed)
        log("\nNext: set the new 'Date / version' in 04_Sources_metadata.xlsx (or add --version "
            f"DOC_ID=\"…\"), then\n  python scripts/update_data.py {pdfs}")
    return results


def main() -> int:
    pack = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "raw" / "GSK_Data_Pack"
    results = check(pack)
    return 0 if all(r["status"] == "unchanged" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
