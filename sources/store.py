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


def quote_found(c: Citation) -> bool:
    doc = docs().get(c.doc_id)
    if doc is None or c.page is None:
        return False
    return _norm(c.quote) in doc["pages"][c.page - 1]["text"]


def enrich(c: Citation) -> Citation:
    doc = docs().get(c.doc_id)
    if doc is None:
        return c
    return c.model_copy(update={"version": doc["version"], "url": doc["url"], "title": doc["title"]})
