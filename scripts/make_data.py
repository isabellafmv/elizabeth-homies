"""One command for all data derived from the GSK data pack.

    python scripts/make_data.py [PACK]      # or: make data
    PACK defaults to data/raw/GSK_Data_Pack

Regenerates, in this order:
  1. data/generated/sources.json    text per PDF page, for citations   (extract_sources.py, poppler)
  2. data/generated/cantons.json    the cantonal table T01              (build_cantons.py)
  3. GSK Data/markdown/*.md         readable copies for people/agents   (pdf_to_markdown.py, pymupdf4llm)
  4. web/src/api/fixtures/*.json    engine answers for mock mode        (dump_demo_fixtures.py)

1 and 3 extract the same PDFs with two tools on purpose: sources.json is what
quotes are checked against (tests/test_quotes.py), the Markdown is for reading.
Every prerequisite is checked first, so a missing tool never leaves half the
outputs regenerated.
"""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def missing_prerequisites(pack: Path) -> list[str]:
    problems = []
    if not pack.is_dir():
        problems.append(f"data pack not found: {pack} (unzip it into data/raw/, see README)")
    elif not (pack / "04_Sources_metadata.xlsx").exists():
        problems.append(f"{pack}/04_Sources_metadata.xlsx missing (needed for sources.json)")
    if shutil.which("pdftotext") is None:
        problems.append("pdftotext not on PATH: brew install poppler / apt install poppler-utils")
    if importlib.util.find_spec("pymupdf4llm") is None:
        problems.append("pymupdf4llm not installed: pip install -e '.[data]'")
    return problems


def run(script: str, *args: str) -> None:
    print(f"\n== {script} {' '.join(args)}", flush=True)
    subprocess.run([sys.executable, str(SCRIPTS / script), *args], cwd=ROOT, check=True)


def main() -> int:
    pack = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "raw" / "GSK_Data_Pack"
    problems = missing_prerequisites(pack)
    if problems:
        print("make_data: nothing regenerated, fix these first:\n  - " + "\n  - ".join(problems),
              file=sys.stderr)
        return 1
    run("extract_sources.py", str(pack))
    run("build_cantons.py", str(pack))
    run("pdf_to_markdown.py")
    run("dump_demo_fixtures.py")
    print("\nmake_data: done. Run `pytest -q` (quotes, cantons, fixtures).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
