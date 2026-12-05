"""Update check: which rules cite a page that changed in a new document version?

Usage:
  python scripts/check_updates.py --pdf D03=path/to/new_version.pdf   # needs poppler (pdftotext)
  python scripts/check_updates.py --new path/to/new_sources.json      # same shape as sources.json
  python scripts/check_updates.py --demo                              # simulated BAG update (pitch)

Compares against data/generated/sources.json. Exit code 1 when a rule needs review,
so it can gate a release. Then re-review the listed rules and run `pytest -q`.
"""
import argparse
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from assistant.update_check import compare, report  # noqa: E402

OLD = ROOT / "data" / "generated" / "sources.json"


def demo_new(old: dict) -> dict:
    """A plausible amendment: D03 p.4 rewords the pregnancy rule, D03 p.3 gains a sentence."""
    new = {"D03": copy.deepcopy(old["D03"])}
    pages = {p["page"]: p for p in new["D03"]["pages"]}
    pages[4]["text"] = pages[4]["text"].replace(
        "sollen Impfungen bei Schwangeren ärztlich angeordnet werden",
        "können Impfungen bei Schwangeren nach ärztlicher Rücksprache in der Apotheke erfolgen")
    pages[3]["text"] += " Ergänzung vom 1. März 2027: siehe Anhang."
    return new


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--old", type=Path, default=OLD)
    ap.add_argument("--new", type=Path, help="sources.json-shaped file with the new version(s)")
    ap.add_argument("--pdf", action="append", default=[], metavar="DOC_ID=PATH")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()

    old = json.loads(a.old.read_text())
    new: dict = json.loads(a.new.read_text()) if a.new else {}
    for spec in a.pdf:
        doc_id, path = spec.split("=", 1)
        from scripts.extract_sources import pdf_pages  # needs pdftotext only here
        new[doc_id] = {"pages": pdf_pages(Path(path))}
    if a.demo:
        new.update(demo_new(old))
    if not new:
        ap.error("give --new, --pdf or --demo")

    findings = compare(old, new)
    print(report(findings))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
