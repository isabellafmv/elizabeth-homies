"""WP2: may THIS pharmacy (its canton) give this vaccine to this person?"""
from __future__ import annotations

import json
from functools import lru_cache

from contracts.models import VACCINE_TABLE_NAMES, CantonResult, Citation, PatientFacts, Vaccine
from engine.config import GENERATED


@lru_cache
def table() -> dict:
    return json.loads((GENERATED / "cantons.json").read_text())


def permission(canton: str, v: Vaccine, patient: PatientFacts) -> CantonResult:
    row = table()["rules"].get(f"{canton}|{VACCINE_TABLE_NAMES[v]}")
    if row is None:
        return CantonResult(
            permission="uncertain", canton=canton,
            citation=Citation(doc_id="T01", quote="No row in the cantonal table"),
        )
    perm = row["permission"]
    if perm == "follow_up_only" and not any(h.vaccine == v for h in patient.history):
        perm = "not_in_list"  # first dose not allowed in this canton
    elif perm == "allowed" and row["min_age"] and patient.age is not None and patient.age < row["min_age"]:
        perm = "below_min_age"
    return CantonResult(
        permission=perm,
        canton=canton,
        low_confidence=row["low_confidence"],
        conflict_note=row["note"] if row["conflict_with_pharmasuisse"] else None,
        citation=Citation(
            doc_id="T01",
            quote=f"{row['source']}: {row['note'] or row['permission']}",
            version=row["source_date"],
            url=row["source_url"],
            title=row["source"],
        ),
    )
