"""WP2: may THIS pharmacy (its canton) give this vaccine to this person?

Deterministic: the answer comes from 02_Cantonal_table.xlsx (doc T01, built into
data/generated/cantons.json) and cantons/flags.yaml. No language model, no free
text: reasons are template ids, citations quote table cells or PDFs verbatim.

`permission()` is the seam to the API (returns the CantonResult only);
`assess()` also returns the reasons, extra citations and missing facts the API
merges into the VaccineAnswer.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from contracts.models import (
    VACCINE_TABLE_NAMES, CantonResult, Citation, HistoryEntry, PatientFacts, Text, Vaccine,
)
from engine.config import GENERATED

FLAGS_FILE = Path(__file__).with_name("flags.yaml")
MIN_READ_CONFIDENCE = 0.8  # same threshold as the engine (engine/evaluate.py)


@dataclass
class CantonVerdict:
    result: CantonResult | None = None
    reasons: list[Text] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    missing_facts: list[str] = field(default_factory=list)
    rule_ids: list[str] = field(default_factory=list)


@lru_cache
def table() -> dict:
    return json.loads((GENERATED / "cantons.json").read_text())


@lru_cache
def flags() -> dict:
    return yaml.safe_load(FLAGS_FILE.read_text())


def _row_citation(row: dict, quote: str) -> Citation:
    """A cell of the cantonal table, attributed to the cantonal source of that row."""
    return Citation(doc_id="T01", quote=quote, version=row["source_date"],
                    url=row["source_url"], title=row["source"])


# Row T01 of 04_Sources_metadata.xlsx: the table's own assessment cells
# (Status, Second check, ...) are cited as the table, not as the cantonal law.
TABLE_TITLE = "Cantonal table: vaccinations allowed in pharmacies (8 vaccines × 26 cantons)"
TABLE_VERSION = "Freeze date 02.12.2026"


def _table_citation(quote: str) -> Citation:
    return Citation(doc_id="T01", quote=quote, version=TABLE_VERSION, title=TABLE_TITLE)


def _pharmasuisse_citation() -> Citation:
    return Citation(**flags()["pharmasuisse_defers"])


# --- 1. Which source decides, and do the sources disagree? -----------------

def _decided_by(row: dict) -> str:
    """Highest-ranked source the row actually rests on (flags.yaml: precedence)."""
    available = {"pharmasuisse"}
    if "pharmaSuisse only" not in (row["status"] or ""):
        available.add("cantonal")
    return next(s for s in flags()["precedence"] if s in available)


def _conflict(row: dict) -> Text | None:
    """The two sources disagree: say what each says; the cantonal text wins."""
    c = row["canton"]
    ps, own = row["pharmasuisse"], row["permission_raw"]
    if ps != own:
        if ps == "Allowed":
            return Text(template="canton_conflict_ps_allows", params={"canton": c})
        return Text(template="canton_conflict_ps_restricts", params={"canton": c})
    if "prevails" in (row["note"] or ""):
        if row["min_age"]:
            return Text(template="canton_conflict_min_age",
                        params={"canton": c, "min_age": row["min_age"]})
        return Text(template="canton_conflict_detail", params={"canton": c})
    return None


# --- 2. Confidence flags ---------------------------------------------------

def _confidence(row: dict, canton: str) -> tuple[list[Text], list[Citation], list[str]]:
    reasons, cites, ids = [], [], []
    params = {"canton": canton, "date": row["source_date"]}
    flag = flags()["canton_flags"].get(canton)
    if flag:
        reasons.append(Text(template=flag["reason"], params=params))
        cites.append(_table_citation(flag["quote"]))  # verified by tests/test_cantons.py
        ids.append(flag["id"])
    for sf in flags()["status_flags"]:
        if sf["match"] in (row["status"] or "") and sf["id"] not in ids:
            reasons.append(Text(template=sf["reason"], params=params))
            cites.append(_table_citation(row["status"]))
            ids.append(sf["id"])
    return reasons, cites, ids


# --- 3. Follow-up-only cantons (GR) -----------------------------------------

def _usable(h: HistoryEntry) -> bool:
    return h.date is not None and (h.confidence >= MIN_READ_CONFIDENCE or h.confirmed)


def _follow_up(row: dict, v: Vaccine, patient: PatientFacts, verdict: CantonVerdict) -> str:
    c = row["canton"]
    doses = [h for h in patient.history if h.vaccine == v]
    proven = sorted((h for h in doses if _usable(h)), key=lambda h: h.date)
    if proven:
        verdict.reasons.append(Text(template="canton_follow_up_prior_dose",
                                    params={"canton": c, "date": proven[-1].date.isoformat()}))
        verdict.rule_ids.append("canton.follow_up.prior_dose")
        return "allowed"
    if doses:  # entries exist but are unreadable or unconfirmed: ask, don't guess
        verdict.reasons.append(Text(template="canton_follow_up_history_unclear", params={"canton": c}))
        verdict.rule_ids.append("canton.follow_up.unclear")
        return "uncertain"
    if patient.has_record == "unknown":
        verdict.missing_facts.append("has_record")
    verdict.reasons.append(Text(template="canton_follow_up_first_dose", params={"canton": c}))
    verdict.rule_ids.append("canton.follow_up.first_dose")
    return "follow_up_only"


# --- Entry points -----------------------------------------------------------

def assess(canton: str, v: Vaccine, patient: PatientFacts) -> CantonVerdict:
    row = table()["rules"].get(f"{canton}|{VACCINE_TABLE_NAMES[v]}")
    if row is None:
        return CantonVerdict(
            result=CantonResult(permission="uncertain", canton=canton, low_confidence=True,
                                citation=_pharmasuisse_citation()),
            reasons=[Text(template="canton_no_row", params={"canton": canton})],
            rule_ids=["canton.no_row"],
        )

    verdict = CantonVerdict()
    verdict.rule_ids.append(f"canton.source.{_decided_by(row)}")

    perm = row["permission"]
    if perm == "follow_up_only":
        perm = _follow_up(row, v, patient, verdict)
    if perm == "allowed" and row["min_age"]:
        if patient.age is None:
            verdict.missing_facts.append("age")
        elif patient.age < row["min_age"]:
            perm = "below_min_age"
            verdict.reasons.append(Text(template="canton_min_age",
                                        params={"canton": canton, "min_age": row["min_age"]}))
            verdict.rule_ids.append("canton.min_age")

    conflict = _conflict(row)
    if conflict:
        verdict.reasons.append(conflict)
        verdict.citations.append(_pharmasuisse_citation())
        verdict.rule_ids.append("canton.conflict.cantonal_prevails")

    conf_reasons, conf_cites, conf_ids = _confidence(row, canton)
    verdict.reasons += conf_reasons
    verdict.citations += conf_cites
    verdict.rule_ids += conf_ids

    verdict.result = CantonResult(
        permission=perm,
        canton=canton,
        low_confidence=bool(conf_ids),
        conflict_note=row["note"] if conflict else None,  # verbatim table cell
        citation=_row_citation(row, row["note"] or row["permission_raw"]),
    )
    return verdict


def permission(canton: str, v: Vaccine, patient: PatientFacts) -> CantonResult:
    return assess(canton, v, patient).result
