"""One command for all data derived from the GSK data pack.

    python scripts/make_data.py [PACK]      # or: make data
    PACK defaults to data/raw/GSK_Data_Pack

Regenerates, in this order (the first two steps take an output dir: build()):
  1. data/generated/sources.json    text per PDF page, for citations   (extract_sources.py, poppler)
  2. data/generated/cantons.json    the cantonal table T01              (build_cantons.py)
  3. GSK Data/markdown/*.md         readable copies for people/agents   (pdf_to_markdown.py, pymupdf4llm)
  4. web/src/api/fixtures/*.json    engine answers for mock mode        (dump_demo_fixtures.py)
  5. data/generated/VERSION.json    data version (date + content hash), per-document versions

This is the developer's full rebuild, straight into data/generated. To bring in NEW
data (a new PDF version, a new cantonal table) use scripts/update_data.py instead:
it builds the same steps into data/staging, reports the affected rules and only
promotes after review and tests.

1 and 3 extract the same PDFs with two tools on purpose: sources.json is what
quotes are checked against (tests/test_quotes.py), the Markdown is for reading.
Every prerequisite is checked first, so a missing tool never leaves half the
outputs regenerated.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(ROOT))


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


def run(script: str, *args: str, env: dict | None = None) -> None:
    print(f"\n== {script} {' '.join(args)}", flush=True)
    subprocess.run([sys.executable, str(SCRIPTS / script), *args], cwd=ROOT, check=True,
                   env={**os.environ, **(env or {})})


def write_version(out_dir: Path, docs: dict, table: Path, table_version: str = "",
                  built_by: str = "make_data") -> dict:
    """out_dir/VERSION.json: which data this is (shown as data_version in /health and
    every EvaluateResponse). scripts/update_data.py writes the same, plus review info."""
    from scripts.update_data import _rules_version, _sha, rules_hash
    from sources.store import content_hash
    v = {"data_version": f"{dt.date.today().isoformat()}.{content_hash(out_dir)}",
         "docs": {k: {"version": d["version"], "sha256": d["sha256"], "file": d["file"],
                      "public": d["public"]} for k, d in sorted(docs.items())},
         "table": {"file": table.name, "sha256": _sha(table), "version": table_version},
         "rules_version": _rules_version(), "rules_hash": rules_hash(),
         "built_at": dt.datetime.now().isoformat(timespec="seconds"), "built_by": built_by}
    (out_dir / "VERSION.json").write_text(json.dumps(v, ensure_ascii=False, indent=1) + "\n")
    return v


def build(pack: Path, out_dir: Path) -> None:
    """All steps into out_dir (data files) and the repo (Markdown, fixtures)."""
    from scripts import build_cantons, extract_sources
    print(f"\n== extract_sources -> {out_dir}", flush=True)
    docs = extract_sources.build(pack, out_dir)
    print(f"\n== build_cantons -> {out_dir}", flush=True)
    build_cantons.build(pack / "02_Cantonal_table.xlsx", out_dir)
    run("pdf_to_markdown.py")
    run("dump_demo_fixtures.py", env={"NAV_DATA_DIR": str(out_dir)})
    write_version(out_dir, docs, pack / "02_Cantonal_table.xlsx")


def main() -> int:
    pack = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "raw" / "GSK_Data_Pack"
    problems = missing_prerequisites(pack)
    if problems:
        print("make_data: nothing regenerated, fix these first:\n  - " + "\n  - ".join(problems),
              file=sys.stderr)
        return 1
    from engine.config import GENERATED
    build(pack, GENERATED)
    print("\nmake_data: done. Run `pytest -q` (quotes, cantons, fixtures).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
