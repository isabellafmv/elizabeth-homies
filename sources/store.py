"""WP2: source texts by page, used to enrich citations and to verify quotes."""
from __future__ import annotations

import json
import re
from functools import lru_cache

from contracts.models import Citation
from engine.config import GENERATED


@lru_cache
def docs() -> dict:
    return json.loads((GENERATED / "sources.json").read_text())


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
