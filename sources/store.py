"""WP2: source texts by page, used to enrich citations and to verify quotes."""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache

from contracts.models import Citation
from engine.config import GENERATED


@lru_cache
def docs() -> dict:
    return json.loads((GENERATED / "sources.json").read_text())


# Never searchable, whatever the metadata says: the GSK-compiled cantonal table and
# the (fictional) patient booklets. docs/counter-assistant.md §3.
NEVER_PUBLIC = ("T", "B")


def is_public(doc_id: str, doc: dict) -> bool:
    """May this document be searched and sent to a model? The 'public' flag that
    scripts/extract_sources.py copies from 04_Sources_metadata.xlsx; documents built
    before that flag existed fall back to the D-prefix rule (D = official document)."""
    if doc_id.startswith(NEVER_PUBLIC):
        return False
    return bool(doc["public"]) if "public" in doc else doc_id.startswith("D")


def public_doc_ids() -> tuple[str, ...]:
    return tuple(sorted(k for k, d in docs().items() if is_public(k, d)))


def content_hash(data_dir=GENERATED) -> str:
    """Short hash of the data the answers rest on (sources.json + cantons.json)."""
    h = hashlib.sha256()
    for name in ("sources.json", "cantons.json"):
        f = data_dir / name
        h.update(name.encode() + b"\0" + (f.read_bytes() if f.exists() else b"") + b"\0")
    return h.hexdigest()[:10]


@lru_cache
def data_version() -> str:
    """Which data answered (audit, next to rules_version; never patient data).
    Set by scripts/update_data.py --promote in VERSION.json; a dev build made with
    `make data` before any promote reports dev.<content hash>."""
    v = GENERATED / "VERSION.json"
    if v.exists():
        return json.loads(v.read_text())["data_version"]
    if not (GENERATED / "sources.json").exists() and not (GENERATED / "cantons.json").exists():
        return "none"
    return f"dev.{content_hash()}"


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("­", "")).strip()


@lru_cache
def table_cells() -> tuple[str, ...]:
    """Every text cell of the cantonal table (T01), as built into cantons.json."""
    t = json.loads((GENERATED / "cantons.json").read_text())
    rows = [*t["rules"].values(), *t["cantons"].values()]
    return tuple(_norm(str(v)) for r in rows for v in r.values() if isinstance(v, str))


def quote_found(c: Citation) -> bool:
    if c.doc_id == "T01":  # a spreadsheet has no pages: the quote must sit inside one cell
        q = _norm(c.quote)
        return bool(q) and any(q in cell for cell in table_cells())
    doc = docs().get(c.doc_id)
    if doc is None or c.page is None:
        return False
    return _norm(c.quote) in doc["pages"][c.page - 1]["text"]


def enrich(c: Citation) -> Citation:
    doc = docs().get(c.doc_id)
    if doc is None:
        return c
    return c.model_copy(update={"version": doc["version"], "url": doc["url"], "title": doc["title"]})
