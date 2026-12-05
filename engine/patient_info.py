"""Patient information per vaccine (rules/_patient_info.yaml): what it protects against
and what to expect after it, each a template id plus its verbatim sources.

Fixed text written by the team from the cited passages; it decides nothing and never
looks at the patient. Served with every answer (VaccineAnswer.patient_info) so the
patient sheet needs no extra call. A section without a source is simply absent; the
general safety sentence (D01 p.43) is added only next to a vaccine's own side effects,
so a vaccine without a side-effect source shows no "what to expect" at all.
"""
from __future__ import annotations

from functools import lru_cache

import yaml

from contracts.models import Citation, PatientInfo, Text, Vaccine
from engine.config import RULES_DIR

SECTIONS = ("benefit", "side_effects")


@lru_cache
def patient_info_rules() -> dict:
    return yaml.safe_load((RULES_DIR / "_patient_info.yaml").read_text())


def _entry(section: str, e: dict, cites: dict) -> PatientInfo:
    return PatientInfo(section=section, text=Text(template=e["template"]),
                       citations=[Citation(**cites[c]) for c in e["citations"]])


def patient_info(v: Vaccine, rules: dict | None = None) -> list[PatientInfo]:
    rules = rules or patient_info_rules()
    cites = rules["citations"]
    mine = (rules.get("vaccines") or {}).get(v.value) or {}
    out = [_entry(s, mine[s], cites) for s in SECTIONS if mine.get(s)]
    if mine.get("side_effects") and rules.get("general"):
        out.append(_entry("general_safety", rules["general"], cites))
    # Cost passages: general, for every vaccine; the patient's coverage decides which one shows.
    for key, section in (("rule", "cost_rule"), ("franchise", "cost_franchise")):
        if (rules.get("cost") or {}).get(key):
            out.append(_entry(section, rules["cost"][key], cites))
    return out
