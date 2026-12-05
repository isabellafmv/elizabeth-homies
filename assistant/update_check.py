"""WP2: when a document gets a new version, which rules must be re-reviewed?

Compares the old and new text page by page and lists every cited passage whose
page changed, whose quote moved to another page, or whose quote is gone.
Covers engine/rules/*.yaml (WP1) and cantons/flags.yaml (WP2).
Used by scripts/check_updates.py; docs/counter-assistant.md §2.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
RULE_FILES = [*sorted((ROOT / "engine" / "rules").glob("*.yaml")), ROOT / "cantons" / "flags.yaml"]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("­", "")).strip()


@dataclass
class CitedPassage:
    file: str
    cite_id: str
    doc_id: str
    page: int
    quote: str
    rule_ids: list[str] = field(default_factory=list)


@dataclass
class Finding:
    passage: CitedPassage
    change: str                  # "quote_missing" | "quote_moved" | "page_changed"
    new_pages: list[int] = field(default_factory=list)  # where the quote is now


def _rule_refs(node, prefix: str, out: dict[str, list[str]]) -> None:
    """citation id -> ids of the rules that use it (any dict with id + citations)."""
    if isinstance(node, dict):
        rid = node.get("id") or prefix
        refs = node.get("citations") if isinstance(node.get("citations"), list) else []
        if isinstance(node.get("citation"), str):
            refs = [*refs, node["citation"]]
        for c in refs:
            out.setdefault(c, []).append(rid)
        for k, v in node.items():
            if k != "citations":
                _rule_refs(v, f"{prefix}.{k}", out)
    elif isinstance(node, list):
        for v in node:
            _rule_refs(v, prefix, out)


def cited_passages(files: list[Path] = RULE_FILES) -> list[CitedPassage]:
    found = []
    for f in files:
        data = yaml.safe_load(f.read_text()) or {}
        refs: dict[str, list[str]] = {}
        _rule_refs(data, f.stem.lstrip("_"), refs)
        cites = dict(data.get("citations") or {})
        if "pharmasuisse_defers" in data:  # cantons/flags.yaml
            cites["pharmasuisse_defers"] = data["pharmasuisse_defers"]
            refs.setdefault("pharmasuisse_defers", ["canton.conflict.cantonal_prevails"])
        for cid, c in cites.items():
            if c.get("page") is None:
                continue  # T01 table cells: checked by tests/test_cantons.py instead
            found.append(CitedPassage(f.name, cid, c["doc_id"], int(c["page"]), c["quote"],
                                      refs.get(cid, [])))
    return found


def compare(old: dict, new: dict, files: list[Path] = RULE_FILES) -> list[Finding]:
    """old/new: sources.json-shaped dicts {doc_id: {pages: [{page, text}]}}.
    Only documents present in `new` are checked."""
    findings = []
    for p in cited_passages(files):
        if p.doc_id not in new or p.doc_id not in old:
            continue
        old_pages = {x["page"]: _norm(x["text"]) for x in old[p.doc_id]["pages"]}
        new_pages = {x["page"]: _norm(x["text"]) for x in new[p.doc_id]["pages"]}
        q = _norm(p.quote)
        where = sorted(n for n, t in new_pages.items() if q in t)
        if not where:
            findings.append(Finding(p, "quote_missing"))
        elif p.page not in where:
            findings.append(Finding(p, "quote_moved", where))
        elif old_pages.get(p.page) != new_pages.get(p.page):
            findings.append(Finding(p, "page_changed", where))
    order = {"quote_missing": 0, "quote_moved": 1, "page_changed": 2}
    return sorted(findings, key=lambda f: (order[f.change], f.passage.doc_id, f.passage.page))


def report(findings: list[Finding]) -> str:
    if not findings:
        return "No cited page changed. No rule needs review."
    lines = [f"{len(findings)} cited passage(s) need review:"]
    for f in findings:
        p = f.passage
        rules = ", ".join(p.rule_ids) or "(no rule uses it)"
        moved = f" -> now on p.{', '.join(map(str, f.new_pages))}" if f.change == "quote_moved" else ""
        lines.append(f"  [{f.change}] {p.doc_id} p.{p.page}{moved}  {p.file}:{p.cite_id}  rules: {rules}")
    lines.append("Re-review these rules, update their quotes and pages, then run `pytest -q`.")
    return "\n".join(lines)
