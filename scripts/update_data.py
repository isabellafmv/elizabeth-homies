"""Bring in new vaccine data safely: build into staging, report what it changes, promote.

    python scripts/update_data.py [--pack PATH] [--pdf DOC_ID=PATH ...] [--version DOC_ID=TEXT ...]
                                  [--table PATH]                      # 1. build data/staging + REPORT.md
    # 2. read data/staging/REPORT.md; list what you re-reviewed in data/staging/REVIEWED.txt
    python scripts/update_data.py --promote                           # 3. tests + review gate, then live
    python scripts/update_data.py --rollback                          # back to data/previous
    python scripts/update_data.py --demo                              # simulated update (pitch), never promotable

Build (never touches data/generated):
  data/staging/sources.json, cantons.json   same steps as make_data.py, into staging
  data/staging/fixtures/                    mock answers recorded against staging
  data/staging/markdown/                    Markdown of each new PDF (needs pymupdf4llm)
  data/staging/inputs/<repo path>           the new source files, installed on promote
  data/staging/VERSION.json, BUILD.json, REPORT.md
The metadata is the pack's sheet plus sources/extra/sources_extra.yaml (P01…, PDFs next to it;
a new P-document PDF is installed there on promote).
A new PDF needs a new 'Date / version' in 04_Sources_metadata.xlsx (or --version);
a changed text under an unchanged version is refused. A new row in the metadata is a
new document. Exit code: 0 nothing affected, 1 review needed, 2 build error.

Promote: refuses unless every finding in BUILD.json is reviewed (its citation was
updated in the rule file, or its key is in REVIEWED.txt with the reviewer's initials)
and `pytest -q` passes against staging (NAV_DATA_DIR). Then data/generated moves to
data/previous, staging moves into place, and the inputs, Markdown and fixtures are
installed (old copies kept in data/previous/_installed for --rollback).
The running API reads the data once: restart it to load the new version.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from assistant.update_check import RULE_FILES, Finding, compare  # noqa: E402
from scripts import build_cantons, extract_sources, make_data  # noqa: E402
from sources.store import content_hash  # noqa: E402

PACK_FOLDER_IN_REPO = "GSK Data"          # committed copy of the pack (Markdown is built from it)
PDF_FOLDER_IN_REPO = "GSK Data/Official Docs"
FIXTURES_IN_REPO = "web/src/api/fixtures"
MARKDOWN_IN_REPO = "GSK Data/markdown"
EXTRA_FOLDER_IN_REPO = "sources/extra"    # official documents added to the pack (sources_extra.yaml)
BUILD_FILES = {"BUILD.json", "REPORT.md", "REVIEWED.txt", "VERSION.json"}  # written per build
INITIALS = re.compile(r"^[A-Za-z]{2,4}$")
# Answer fields compared for the golden cases (decisions, not the wording of citations).
GOLDEN_FIELDS = ["status", "next_date", "coverage", "may_vaccinate_here", "canton.permission",
                 "canton.low_confidence", "missing_facts", "reasons.template", "rule_ids"]
# Row fields of cantons.json, in report order.
ROW_FIELDS = ["permission", "permission_raw", "min_age", "prescription", "note", "pharmasuisse",
              "status", "source", "source_url", "source_date", "general_conditions", "second_check",
              "canton_status", "low_confidence", "conflict_with_pharmasuisse"]


class BuildError(Exception):
    """The new data cannot be built (exit 2). Nothing in data/generated changed."""


@dataclass
class Paths:
    root: Path = ROOT
    generated: Path = ROOT / "data" / "generated"
    staging: Path = ROOT / "data" / "staging"
    previous: Path = ROOT / "data" / "previous"
    rolled_back: Path = ROOT / "data" / "rolled_back"
    pack: Path = ROOT / "data" / "raw" / "GSK_Data_Pack"


@dataclass
class Item:
    """One thing a person must look at before promote. `key` goes into REVIEWED.txt."""
    kind: str                     # pdf | document | canton_row | canton | national | golden
    key: str
    title: str
    details: list[str] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)
    cite: dict | None = None      # pdf: the citation as it was at build time


# --- small helpers ------------------------------------------------------------

def _read_json(p: Path) -> dict:
    return json.loads(p.read_text()) if p.exists() else {}


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _pages_text(doc: dict) -> list[str]:
    return [extract_sources.norm(p["text"]) for p in doc.get("pages", [])]


def rules_hash() -> str:
    h = hashlib.sha256()
    for f in RULE_FILES:
        h.update(f.name.encode() + b"\0" + f.read_bytes())
    return h.hexdigest()[:10]


def _rules_version() -> str:
    from engine.config import RULES_VERSION
    return RULES_VERSION


def _kv(specs: list[str], flag: str) -> dict[str, str]:
    out = {}
    for s in specs:
        if "=" not in s:
            raise BuildError(f"{flag} needs DOC_ID=VALUE, got {s!r}")
        k, v = s.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def _sub_env(data_dir: Path, fixtures_dir: Path | None = None) -> dict:
    env = {**os.environ, "NAV_DATA_DIR": str(data_dir)}
    if fixtures_dir:
        env["NAV_FIXTURES_DIR"] = str(fixtures_dir)
    return env


def record_fixtures(data_dir: Path, out_dir: Path) -> None:
    """Mock-mode answers recorded by the engine running on data_dir (in a subprocess, so the
    engine's caches load that data and nothing else)."""
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "dump_demo_fixtures.py")], cwd=ROOT,
                       env=_sub_env(data_dir, out_dir), capture_output=True, text=True)
    if r.returncode:
        raise BuildError(f"recording the mock fixtures failed:\n{r.stdout}{r.stderr[-2000:]}")


# --- golden cases: answer before -> after ---------------------------------------

def golden_answers() -> dict:
    """Every golden case through api.service.evaluate(), reduced to GOLDEN_FIELDS.
    Runs on whatever NAV_DATA_DIR points at (called in a subprocess)."""
    from api.service import evaluate
    from contracts.models import EvaluateRequest
    out = {}
    for path in sorted((ROOT / "tests" / "golden").glob("*.yaml")):
        case = yaml.safe_load(path.read_text())
        res = evaluate(EvaluateRequest(**case["request"])).model_dump(mode="json")
        per = {"next_questions": res["next_questions"]}
        for a in res["answers"]:
            vals = {}
            for f in GOLDEN_FIELDS:
                v = a
                for part in f.split("."):
                    v = [x[part] for x in v] if isinstance(v, list) else (v or {}).get(part)
                vals[f] = v
            per[a["vaccine"]] = vals
        out[path.stem] = per
    return out


def _golden_on(data_dir: Path) -> dict:
    r = subprocess.run([sys.executable, str(Path(__file__)), "--dump-golden"], cwd=ROOT,
                       env=_sub_env(data_dir), capture_output=True, text=True)
    if r.returncode:
        raise BuildError(f"golden cases could not run on {data_dir}:\n{r.stderr[-2000:]}")
    return json.loads(r.stdout)


def _expected_paths() -> dict[str, set[str]]:
    """case -> {'vaccine.field'} its `expect` checks (tests/test_golden.py fails on those)."""
    out = {}
    for path in sorted((ROOT / "tests" / "golden").glob("*.yaml")):
        exp = (yaml.safe_load(path.read_text()) or {}).get("expect") or {}
        out[path.stem] = {f"{v}.{f}" for v, fields in exp.items() for f in fields}
    return out


def golden_diff(before: dict, after: dict, expected: dict[str, set[str]] | None = None) -> list[Item]:
    """Golden cases whose answer changed, field by field. Evidence for the reviewer, not a
    sign-off item: a change to a field the case expects fails pytest until `expect` is updated."""
    expected = expected if expected is not None else _expected_paths()
    items = []
    for case in sorted(after):
        old, new = before.get(case, {}), after[case]
        lines, hits = [], []
        for part in sorted(set(old) | set(new)):
            o, n = old.get(part), new.get(part)
            if part == "next_questions":
                if o != n:
                    lines.append(f"next_questions: {_fmt(o)} → {_fmt(n)}")
                continue
            for f in GOLDEN_FIELDS:
                ov, nv = (o or {}).get(f), (n or {}).get(f)
                if ov != nv:
                    lines.append(f"{part}.{f}: {_fmt(ov)} → {_fmt(nv)}")
                    here = f"{part}.{f}"
                    if any(e == here or e.startswith(here + ".") or here.startswith(e + ".")
                           for e in expected.get(case, ())):
                        hits.append(here)
        if lines:
            items.append(Item("golden", f"golden:{case}", "expected answer changed: update `expect` or the data"
                              if hits else "answer changed (not in its `expect`)", lines, hits))
    return items


# --- cantonal table: old vs new cantons.json ------------------------------------

def _flags() -> dict:
    return yaml.safe_load((ROOT / "cantons" / "flags.yaml").read_text())


def _fmt(v) -> str:
    return json.dumps(v, ensure_ascii=False)


def _row_rules(canton: str, changed: set[str], old: dict, new: dict, flags: dict) -> list[str]:
    """Rule ids of the canton layer (cantons/lookup.py, flags.yaml) a changed row can affect."""
    ids = set()
    if {"permission", "permission_raw"} & changed:
        ids.add("canton.permission")
        if "follow_up_only" in {old.get("permission"), new.get("permission")}:
            ids.add("canton.follow_up")
    if "min_age" in changed:
        ids.add("canton.min_age")
    if {"pharmasuisse", "note", "conflict_with_pharmasuisse", "permission_raw"} & changed:
        ids.add("canton.conflict.cantonal_prevails")
    if {"status", "low_confidence"} & changed:
        ids.add("canton.source")
        for f in flags.get("status_flags", []):
            if f["match"] in (old.get("status") or "") or f["match"] in (new.get("status") or ""):
                ids.add(f["id"])
    if {"second_check", "general_conditions", "canton_status"} & changed and canton in flags.get("canton_flags", {}):
        ids.add(flags["canton_flags"][canton]["id"])
    return sorted(ids)


def canton_diff(old: dict, new: dict, flags: dict | None = None) -> list[Item]:
    """Row by row: every changed field of every 'CANTON|Vaccine' row, every changed
    canton-level cell, and the national rules sheet."""
    flags = flags if flags is not None else _flags()
    items = []
    o_rules, n_rules = old.get("rules", {}), new.get("rules", {})
    for key in sorted(set(o_rules) | set(n_rules)):
        o, n = o_rules.get(key), n_rules.get(key)
        canton = key.split("|", 1)[0]
        if o is None or n is None:
            items.append(Item("canton_row", key, f"row {key} {'added' if o is None else 'removed'}",
                              rules=_row_rules(canton, set(ROW_FIELDS), o or {}, n or {}, flags)))
            continue
        extra = sorted((set(o) | set(n)) - set(ROW_FIELDS))
        fields = [f for f in [*ROW_FIELDS, *extra] if o.get(f) != n.get(f)]
        if fields:
            items.append(Item("canton_row", key, f"row {key} changed",
                              [f"{f}: {_fmt(o.get(f))} → {_fmt(n.get(f))}" for f in fields],
                              _row_rules(canton, set(fields), o, n, flags)))
    o_c, n_c = old.get("cantons", {}), new.get("cantons", {})
    for c in sorted(set(o_c) | set(n_c)):
        o, n = o_c.get(c) or {}, n_c.get(c) or {}
        fields = sorted(f for f in set(o) | set(n) if o.get(f) != n.get(f))
        if not fields:
            continue
        details = [f"{f}: {_fmt(o.get(f))} → {_fmt(n.get(f))}" for f in fields]
        flag = flags.get("canton_flags", {}).get(c)
        if flag and flag["quote"] not in (n.get(flag["field"]) or ""):
            details.append(f"flags.yaml quote for {c} is no longer in its cell ({flag['field']}): update the flag")
        items.append(Item("canton", f"canton:{c}", f"canton {c} (sheet Cantons) changed", details,
                          [flag["id"]] if flag else []))
    if old.get("national_2027") != new.get("national_2027"):
        items.append(Item("national", "national_2027", "sheet National_2027 changed",
                          ["compare the sheet by hand; the engine's national rules cite the official documents"]))
    return items


# --- documents ---------------------------------------------------------------------

def _pdf_items(findings: list[Finding]) -> list[Item]:
    items = []
    for f in findings:
        p = f.passage
        where = f" → now on p.{', '.join(map(str, f.new_pages))}" if f.change == "quote_moved" else ""
        items.append(Item("pdf", f"{p.file}:{p.cite_id}", f"[{f.change}] {p.doc_id} p.{p.page}{where}",
                          [f"quote: “{p.quote}”"], p.rule_ids,
                          {"file": p.file, "cite_id": p.cite_id, "doc_id": p.doc_id, "page": p.page,
                           "quote": p.quote}))
    return items


def _extractor(old: dict, overridden: set[Path], notes: list[str]):
    """pdftotext when available. Without it, a pack file that is not being replaced keeps
    the text already live (sources.json built before file hashes were recorded)."""
    def extract(path: Path) -> list[dict]:
        if shutil.which("pdftotext"):
            return extract_sources.pdf_pages(path)
        doc = next((d for d in old.values() if d.get("file") == Path(path).name), None)
        if doc and Path(path).resolve() not in overridden:
            notes.append(f"{doc['doc_id']}: pdftotext not installed, kept the live text "
                         "(no file hash recorded yet; `make data` with poppler records it)")
            return doc["pages"]
        raise BuildError(f"pdftotext not on PATH, needed to extract {path} "
                         "(brew install poppler / apt install poppler-utils)")
    return extract


def _patched_metadata(src: Path, dst: Path, versions: dict[str, str]) -> None:
    """Copy of 04_Sources_metadata.xlsx with the --version values written in, so the next
    `make data` keeps them."""
    import openpyxl
    wb = openpyxl.load_workbook(src)
    ws = wb["Sources"]
    head = [c.value for c in ws[1]]
    id_col, ver_col = head.index("ID") + 1, head.index("Date / version") + 1
    for row in range(2, ws.max_row + 1):
        doc_id = ws.cell(row, id_col).value
        if doc_id in versions:
            ws.cell(row, ver_col).value = versions[doc_id]
    dst.parent.mkdir(parents=True, exist_ok=True)
    wb.save(dst)


def _stage_input(paths: Paths, src: Path, rel: str) -> None:
    """Queue a source file for installation at `rel` (repo path) if it differs from what is there."""
    dest = paths.root / rel
    if dest.exists() and _sha(dest) == _sha(src):
        return
    out = paths.staging / "inputs" / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, out)


def _rel(paths: Paths, p: Path) -> str:
    return p.resolve().relative_to(paths.root.resolve()).as_posix()


# --- 1 + 2. build into staging and write the report ---------------------------------------

def stage(paths: Paths | None = None, *, pack: Path | None = None, pdfs: dict[str, Path] | None = None,
          versions: dict[str, str] | None = None, table: Path | None = None, extract=None,
          golden: bool = True, fixtures: bool = True, markdown: bool = True, demo: bool = False,
          log=print) -> int:
    """Build data/staging and its REPORT.md. Returns 0 (nothing affected) or 1 (review
    needed); raises BuildError (exit 2). Reads data/generated, never writes it."""
    paths = paths or Paths()
    pdfs = {k: Path(v) for k, v in (pdfs or {}).items()}
    versions = dict(versions or {})
    pack = Path(pack) if pack else paths.pack
    if not pack.is_dir():
        raise BuildError(f"data pack not found: {pack}")
    if paths.staging.exists():
        shutil.rmtree(paths.staging)
    paths.staging.mkdir(parents=True)
    notes: list[str] = []

    old_sources = _read_json(paths.generated / "sources.json")
    old_cantons = _read_json(paths.generated / "cantons.json")

    # Sources: metadata rows, then text per page (unchanged files keep their live text).
    rows = extract_sources.metadata(pack)
    doc_rows = {str(m["ID"]): m for m in extract_sources.document_rows(rows)}
    for doc_id, p in pdfs.items():
        if doc_id not in doc_rows:
            raise BuildError(f"{doc_id} is not a document row of 04_Sources_metadata.xlsx or "
                             f"{EXTRA_FOLDER_IN_REPO}/sources_extra.yaml: add a row "
                             "(ID, Folder, File name, Title, Date / version, Source URL, Public) first")
        if not p.is_file():
            raise BuildError(f"{doc_id}: file not found: {p}")
    for doc_id in versions:
        if doc_id not in doc_rows:
            raise BuildError(f"--version {doc_id}: no such document row in the metadata")
    overridden = {p.resolve() for p in pdfs.values()}
    try:
        docs = extract_sources.build(pack, paths.staging, rows=rows, files=pdfs, versions=versions,
                                     previous=old_sources, log=log,
                                     extract=extract or _extractor(old_sources, overridden, notes))
    except (FileNotFoundError, ValueError) as e:
        raise BuildError(str(e)) from e
    table_path = Path(table) if table else pack / "02_Cantonal_table.xlsx"
    if not table_path.is_file():
        raise BuildError(f"cantonal table not found: {table_path}")
    try:
        cantons = build_cantons.build(table_path, paths.staging, log=log)
    except (KeyError, ValueError) as e:
        raise BuildError(f"cantonal table {table_path}: {e!r}") from e

    if demo:
        docs, cantons = _demo_patch(docs, cantons)
        (paths.staging / "sources.json").write_text(json.dumps(docs, ensure_ascii=False, indent=1))
        (paths.staging / "cantons.json").write_text(json.dumps(cantons, ensure_ascii=False, indent=1))

    # Version gate and document changes.
    changed_docs, items = {}, []
    for doc_id, d in docs.items():
        old = old_sources.get(doc_id)
        if old is None:
            changed_docs[doc_id] = d
            items.append(Item("document", f"doc:{doc_id}", f"new document {doc_id}: {d['title']}",
                              [f"version: {d['version']}", f"{len(d['pages'])} pages",
                               f"public: {'yes, will be searchable' if d['public'] else 'no, not searchable'}"]))
            continue
        if _pages_text(old) != _pages_text(d):
            if (d.get("version") or "") == (old.get("version") or ""):
                raise BuildError(
                    f"{doc_id}: the text changed but the version is still {d.get('version')!r}. "
                    f"Update 'Date / version' in 04_Sources_metadata.xlsx or pass --version {doc_id}=\"…\"")
            changed_docs[doc_id] = d
        elif doc_id in pdfs:
            notes.append(f"{doc_id}: the new file has the same text as the live one")
        was_public = old.get("public", doc_id.startswith("D"))
        if was_public != d["public"]:
            items.append(Item("document", f"public:{doc_id}", f"{doc_id} search visibility changed",
                              [f"public: {was_public} → {d['public']}"]))
    for doc_id in sorted(set(old_sources) - set(docs)):
        items.append(Item("document", f"doc:{doc_id}", f"document {doc_id} removed",
                          ["every rule citing it fails tests/test_quotes.py until re-sourced"]))

    findings = compare(old_sources, changed_docs, RULE_FILES)
    items = _pdf_items(findings) + items + canton_diff(old_cantons, cantons)

    # Files not rebuilt here (openapi.json from `make types`, .gitkeep) carry over unchanged;
    # the last update's review files never do (a sign-off is for one build only).
    if paths.generated.is_dir():
        for f in paths.generated.iterdir():
            if f.is_file() and f.name not in BUILD_FILES and not (paths.staging / f.name).exists():
                shutil.copy2(f, paths.staging / f.name)

    if fixtures:
        record_fixtures(paths.staging, paths.staging / "fixtures")
    if golden:
        if (paths.generated / "cantons.json").exists():
            items += golden_diff(_golden_on(paths.generated), _golden_on(paths.staging))
        else:
            notes.append("no live data to compare the golden cases with (first build)")

    # New source files and their Markdown, installed on promote.
    if not demo:
        pack_rel = _rel(paths, paths.pack)
        for doc_id in changed_docs:
            row = doc_rows[doc_id]
            src = pdfs.get(doc_id) or pack / row["Folder"] / row["File name"]
            if row.get("Extra"):  # sources/extra (not the pack): the PDF lives next to its YAML row
                _stage_input(paths, src, f"{EXTRA_FOLDER_IN_REPO}/{row['File name']}")
                if doc_id in versions:
                    notes.append(f"{doc_id}: also write 'Date / version: {versions[doc_id]}' into "
                                 f"{EXTRA_FOLDER_IN_REPO}/sources_extra.yaml (kept for make data)")
                continue
            _stage_input(paths, src, f"{pack_rel}/{row['Folder']}/{row['File name']}")
            _stage_input(paths, src, f"{PDF_FOLDER_IN_REPO}/{row['File name']}")
            if markdown and importlib.util.find_spec("pymupdf4llm"):
                from scripts.pdf_to_markdown import write_one
                write_one(src, paths.staging / "markdown", rel=f"Official Docs/{row['File name']}",
                          name=row["File name"])
            elif markdown:
                notes.append(f"{doc_id}: Markdown not rebuilt (pip install -e '.[data]'); "
                             "run `python scripts/pdf_to_markdown.py` after promote")
        if table or pack != paths.pack:
            _stage_input(paths, table_path, f"{pack_rel}/02_Cantonal_table.xlsx")
            _stage_input(paths, table_path, f"{PACK_FOLDER_IN_REPO}/02_Cantonal_table.xlsx")
        meta = pack / "04_Sources_metadata.xlsx"
        if versions and meta.exists():
            _patched_metadata(meta, paths.staging / "patched_metadata.xlsx", versions)
            meta = paths.staging / "patched_metadata.xlsx"
        if meta.exists():
            _stage_input(paths, meta, f"{pack_rel}/04_Sources_metadata.xlsx")
        (paths.staging / "patched_metadata.xlsx").unlink(missing_ok=True)

    t01 = next((m for m in rows if str(m.get("ID")) == "T01"), {})
    version = make_data.write_version(paths.staging, docs, table_path,
                                      str(t01.get("Date / version") or ""), built_by="update_data")
    build = {"demo": demo, "live_hash": content_hash(paths.generated),
             "staging_hash": content_hash(paths.staging),
             "items": [i.__dict__ for i in items], "notes": notes}
    (paths.staging / "BUILD.json").write_text(json.dumps(build, ensure_ascii=False, indent=1) + "\n")
    (paths.staging / "REPORT.md").write_text(render_report(version, items, notes, paths, demo))
    log("\n" + summary(items, notes, paths))
    return 1 if items else 0


def _demo_patch(docs: dict, cantons: dict) -> tuple[dict, dict]:
    """The pitch scenario: BAG amends D03 (pregnancy wording, p.3 addendum) and Zurich
    changes two table rows. Built in staging only; BUILD.json marks it unpromotable."""
    from scripts.check_updates import demo_new
    docs, cantons = copy.deepcopy(docs), copy.deepcopy(cantons)
    docs["D03"]["pages"] = demo_new(docs)["D03"]["pages"]
    docs["D03"]["version"] = "Amendment of 01.03.2027 (DEMO)"
    zh_flu, zh_hz = cantons["rules"]["ZH|Influenza"], cantons["rules"]["ZH|Herpes zoster (shingles)"]
    zh_flu.update(permission="not_in_list", permission_raw="Not in cantonal list", source_date="01.03.2027")
    zh_hz.update(min_age=65, source_date="01.03.2027")
    return docs, cantons


def render_report(version: dict, items: list[Item], notes: list[str], paths: Paths, demo: bool) -> str:
    def by(*kinds):
        return [i for i in items if i.kind in kinds]
    out = [f"# Data update report{' (DEMO: simulated, cannot be promoted)' if demo else ''}", "",
           f"Staged data version **{version['data_version']}** (rules {version['rules_version']}), "
           f"built {version['built_at']}. The live data is unchanged until "
           "`python scripts/update_data.py --promote`.", "",
           "| Document | Version | Public |", "|---|---|---|"]
    out += [f"| {k} | {d['version']} | {'yes' if d['public'] else 'no'} |" for k, d in version["docs"].items()]
    out += [f"| T01 | {version['table']['version']} ({version['table']['file']}) | no |", ""]
    if not items:
        out += ["**Nothing affected.** No cited passage, document, table row or golden answer changed.", ""]
    sections = [
        ("Cited passages (PDF update check)", by("pdf"),
         "Reviewed when its quote/page is updated in the rule file, or its key is in REVIEWED.txt."),
        ("Documents", by("document"), ""),
        ("Cantonal table, row by row", by("canton_row", "canton", "national"), ""),
        ("Golden cases whose answer changed (before → after)", by("golden"),
         "Evidence for the items above (no sign-off of their own). ⚠ = a field the case expects: "
         "tests/test_golden.py fails until you update its `expect` (if the new answer is right) "
         "or the data."),
    ]
    for title, its, hint in sections:
        if not its:
            continue
        out += [f"## {title} ({len(its)})", ""] + ([hint, ""] if hint else [])
        if its[0].kind == "golden":
            out += _golden_groups(its)
            continue
        for i in its:
            rules = f" · rules: {', '.join(i.rules)}" if i.rules else ""
            out.append(f"- **`{i.key}`** {i.title}{rules}")
            out += [f"  - {d}" for d in i.details]
        out.append("")
    if notes:
        out += ["## Notes", ""] + [f"- {n}" for n in notes] + [""]
    inputs = paths.staging / "inputs"
    installs = sorted(p.relative_to(inputs).as_posix() for p in inputs.rglob("*") if p.is_file()) \
        if inputs.exists() else []
    if installs:
        out += ["## Source files installed on promote", ""] + [f"- `{p}`" for p in installs] + [""]
    if any(needs_signoff(i) for i in items):
        out += ["## Sign-off", "",
                f"Write each key you re-reviewed into `{_rel(paths, paths.staging)}/REVIEWED.txt`, one per line, "
                "followed by your initials (a cited passage whose quote/page you updated needs no line). "
                "Then `python scripts/update_data.py --promote`.", "", "```"]
        out += [f"{i.key}  XX" for i in items if needs_signoff(i)] + ["```", ""]
    return "\n".join(out)


def _golden_groups(its: list[Item]) -> list[str]:
    """Cases with the same change are listed once (most golden cases use one canton)."""
    groups: dict[tuple, list[Item]] = {}
    for i in its:
        groups.setdefault(tuple(i.details), []).append(i)
    out = []
    for details, group in sorted(groups.items(), key=lambda g: -len(g[1])):
        names = ", ".join(f"`{i.key.removeprefix('golden:')}`{' ⚠' if i.rules else ''}" for i in group)
        out.append(f"- {len(group)} case(s): {names}")
        out += [f"  - {d}" for d in details]
    return out + [""]


def needs_signoff(i) -> bool:
    return (i.kind if isinstance(i, Item) else i["kind"]) != "golden"


def summary(items: list[Item], notes: list[str], paths: Paths) -> str:
    if items:
        kinds: dict[str, int] = {}
        for i in items:
            kinds[i.kind] = kinds.get(i.kind, 0) + 1
        head = "update_data: REVIEW NEEDED: " + ", ".join(f"{n} {k}" for k, n in kinds.items())
    else:
        head = "update_data: nothing affected."
    sign = [i for i in items if needs_signoff(i)]
    gold = [i for i in items if not needs_signoff(i)]
    lines = [head] + [f"  {i.key}  {i.title}" for i in sign[:40]]
    if len(sign) > 40:
        lines.append(f"  … {len(sign) - 40} more")
    if gold:
        warn = [i.key.removeprefix("golden:") for i in gold if i.rules]
        lines.append(f"  {len(gold)} golden case(s) answer differently"
                     + (f"; {len(warn)} in a field they expect (pytest fails until updated): "
                        + ", ".join(warn[:8]) + (" …" if len(warn) > 8 else "") if warn else ""))
    lines += [f"  note: {n}" for n in notes]
    lines.append(f"Report: {paths.staging / 'REPORT.md'}  Next: review, then --promote.")
    return "\n".join(lines)


# --- 3. gate and promote, rollback -------------------------------------------------------

def read_reviewed(path: Path) -> tuple[dict[str, str], list[str]]:
    """REVIEWED.txt: '<key>  <INITIALS>' per line, '#' starts a comment.
    Returns {key: initials} and the lines without valid initials."""
    keys, bad = {}, []
    if not path.exists():
        return keys, bad
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.rsplit(None, 1)
        if len(parts) == 2 and INITIALS.match(parts[1]) and parts[1].upper() != "XX":
            keys[parts[0].strip()] = parts[1]
        else:
            bad.append(line)
    return keys, bad


def _current_cite(file: str, cite_id: str) -> dict | None:
    f = next((p for p in RULE_FILES if p.name == file), None)
    if f is None:
        return None
    data = yaml.safe_load(f.read_text()) or {}
    c = (data.get("citations") or {}).get(cite_id)
    if c is None and cite_id == "pharmasuisse_defers":
        c = data.get("pharmasuisse_defers")
    return c


def unreviewed(items: list[dict], reviewed: dict[str, str]) -> list[dict]:
    left = []
    for i in items:
        if not needs_signoff(i) or i["key"] in reviewed:
            continue
        if i["kind"] == "pdf":
            if i["rules"] and all(r in reviewed for r in i["rules"]):
                continue
            now, was = _current_cite(i["cite"]["file"], i["cite"]["cite_id"]), i["cite"]
            if now is None or (now.get("doc_id"), now.get("page"), now.get("quote")) != \
                    (was["doc_id"], was["page"], was["quote"]):
                continue  # citation updated (or removed) in the rule file; tests check the new one
        left.append(i)
    return left


def run_pytest(staging: Path) -> bool:
    r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT,
                       env=_sub_env(staging, staging / "fixtures"))
    return r.returncode == 0


def promote(paths: Paths | None = None, *, run_tests=run_pytest, fixtures: bool = True, log=print) -> int:
    paths = paths or Paths()
    build = _read_json(paths.staging / "BUILD.json")
    if not build:
        log(f"promote: nothing staged ({paths.staging / 'BUILD.json'} missing). Run update_data.py first.")
        return 1
    if build.get("demo"):
        log("promote: refused, this is a --demo build (simulated data); it can never go live.")
        return 1
    if content_hash(paths.staging) != build["staging_hash"]:
        log("promote: refused, staging was changed after the build. Run update_data.py again.")
        return 1
    if content_hash(paths.generated) != build["live_hash"]:
        log("promote: refused, the live data changed since this build (stale report). Run update_data.py again.")
        return 1
    reviewed, bad = read_reviewed(paths.staging / "REVIEWED.txt")
    left = unreviewed(build["items"], reviewed)
    if bad or left:
        log("promote: refused, not reviewed yet:")
        log("\n".join([f"  REVIEWED.txt line without initials: {b!r}" for b in bad] +
                      [f"  {i['key']}  {i['title']}" for i in left]))
        log(f"Re-review them, then add each key with your initials to {paths.staging / 'REVIEWED.txt'}.")
        return 1
    if fixtures:  # re-record: rule files may have changed during the review
        shutil.rmtree(paths.staging / "fixtures", ignore_errors=True)
        record_fixtures(paths.staging, paths.staging / "fixtures")
    log("promote: running pytest -q against staging …")
    if not run_tests(paths.staging):
        log("promote: refused, tests fail against the staged data (nothing changed).")
        return 1

    # Collect what to install before anything moves.
    installs: list[tuple[Path, str]] = []
    inputs = paths.staging / "inputs"
    if inputs.exists():
        installs += [(p, p.relative_to(inputs).as_posix()) for p in sorted(inputs.rglob("*")) if p.is_file()]
    for sub, rel in (("fixtures", FIXTURES_IN_REPO), ("markdown", MARKDOWN_IN_REPO)):
        folder = paths.staging / sub
        for p in sorted(folder.glob("*")) if folder.exists() else []:
            dest = paths.root / rel / p.name
            if not dest.exists() or _sha(dest) != _sha(p):
                installs.append((p, f"{rel}/{p.name}"))

    # Back up what is live (one rename), install, move staging into place (one rename).
    if paths.previous.exists():
        shutil.rmtree(paths.previous)
    if paths.generated.exists():
        paths.generated.rename(paths.previous)
    else:
        paths.previous.mkdir(parents=True)
    manifest = []
    for src, rel in installs:
        dest = paths.root / rel
        existed = dest.exists()
        if existed:
            backup = paths.previous / "_installed" / rel
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dest, backup)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        manifest.append({"path": rel, "existed": existed})
        log(f"  installed {rel}")
    (paths.previous / "_installed.json").write_text(json.dumps(manifest, indent=1) + "\n")
    for sub in ("inputs", "fixtures", "markdown"):
        shutil.rmtree(paths.staging / sub, ignore_errors=True)
    paths.staging.rename(paths.generated)

    v = _read_json(paths.generated / "VERSION.json")
    v["promoted_at"] = dt.datetime.now().isoformat(timespec="seconds")
    v["rules_hash"], v["rules_version"] = rules_hash(), _rules_version()
    (paths.generated / "VERSION.json").write_text(json.dumps(v, ensure_ascii=False, indent=1) + "\n")
    log(f"promote: data {v['data_version']} is live. Restart the API to load it "
        f"(old data in {paths.previous}; --rollback restores it).")
    old = _read_json(paths.previous / "VERSION.json")
    if old.get("rules_hash", v["rules_hash"]) != v["rules_hash"] and old.get("rules_version") == v["rules_version"]:
        log(f"reminder: rule files changed since the last promote but RULES_VERSION is still "
            f"{v['rules_version']!r}: bump it in engine/config.py, then `make fixtures`.")
    return 0


def rollback(paths: Paths | None = None, log=print) -> int:
    paths = paths or Paths()
    if not paths.previous.exists():
        log(f"rollback: nothing to restore ({paths.previous} missing).")
        return 1
    manifest_file = paths.previous / "_installed.json"
    for m in json.loads(manifest_file.read_text()) if manifest_file.exists() else []:
        dest = paths.root / m["path"]
        if m["existed"]:
            shutil.copy2(paths.previous / "_installed" / m["path"], dest)
        else:
            dest.unlink(missing_ok=True)
        log(f"  restored {m['path']}")
    shutil.rmtree(paths.previous / "_installed", ignore_errors=True)
    manifest_file.unlink(missing_ok=True)
    if paths.rolled_back.exists():
        shutil.rmtree(paths.rolled_back)
    if paths.generated.exists():
        paths.generated.rename(paths.rolled_back)
    paths.previous.rename(paths.generated)
    v = _read_json(paths.generated / "VERSION.json")
    log(f"rollback: data {v.get('data_version', '(unversioned)')} is live again "
        f"(the rolled-back data is in {paths.rolled_back}). Restart the API.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pack", type=Path, help="a whole new data pack (default data/raw/GSK_Data_Pack)")
    ap.add_argument("--pdf", action="append", default=[], metavar="DOC_ID=PATH", help="new version of one document")
    ap.add_argument("--version", action="append", default=[], metavar="DOC_ID=TEXT",
                    help="version string of the new document, if the metadata sheet does not have it yet")
    ap.add_argument("--table", type=Path, help="new 02_Cantonal_table.xlsx")
    ap.add_argument("--demo", action="store_true", help="simulated update for the pitch (never promotable)")
    ap.add_argument("--no-golden", action="store_true", help="skip the golden before/after comparison")
    ap.add_argument("--promote", action="store_true", help="tests + review gate, then make staging live")
    ap.add_argument("--rollback", action="store_true", help="restore data/previous")
    ap.add_argument("--dump-golden", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.dump_golden:
        print(json.dumps(golden_answers(), ensure_ascii=False))
        return 0
    try:
        if a.promote:
            return promote()
        if a.rollback:
            return rollback()
        return stage(pack=a.pack, pdfs=_kv(a.pdf, "--pdf"), versions=_kv(a.version, "--version"),
                     table=a.table, golden=not a.no_golden, demo=a.demo)
    except BuildError as e:
        print(f"update_data: build error, nothing promoted: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
