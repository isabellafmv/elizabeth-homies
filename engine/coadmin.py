"""Same-visit answers for pairs of vaccines (engine/rules/_coadministration.yaml).

Deterministic lookup: a listed pair gives its cited outcome; an unlisted pair gives
'coadmin_unknown' ("I don't know, check the product information"), never a yes.
"""
from __future__ import annotations

from functools import lru_cache

import yaml

from contracts.models import Citation, Text, Vaccine
from engine.config import RULES_DIR
from engine.loader import citations


@lru_cache
def table() -> dict:
    return yaml.safe_load((RULES_DIR / "_coadministration.yaml").read_text())


def pair(a: Vaccine, b: Vaccine) -> tuple[str, Text, list[Citation]]:
    """(rule id, reason shown on `a`'s answer, citations) for giving `a` together with `b`."""
    for p in table()["pairs"]:
        if {a.value, b.value} == set(p["vaccines"]):
            return p["id"], Text(template=p["reason"], params={"other": b.value}), citations(table(), p["citations"])
    ids = "+".join(sorted((a.value, b.value)))
    return f"coadmin.{ids}.unknown", Text(template="coadmin_unknown", params={"other": b.value}), []
