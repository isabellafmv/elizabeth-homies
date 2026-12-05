from __future__ import annotations

from functools import lru_cache

import yaml

from contracts.models import Citation, Vaccine
from engine.config import RULES_DIR


@lru_cache
def hard_stops() -> dict:
    return yaml.safe_load((RULES_DIR / "_hard_stops.yaml").read_text())


@lru_cache
def coadmin_rules() -> dict:
    return yaml.safe_load((RULES_DIR / "_coadministration.yaml").read_text())


@lru_cache
def coverage_rules() -> dict:
    return yaml.safe_load((RULES_DIR / "_coverage.yaml").read_text())


@lru_cache
def vaccine_rules(v: Vaccine) -> dict | None:
    path = RULES_DIR / f"{v.value}.yaml"
    return yaml.safe_load(path.read_text()) if path.exists() else None


def citations(rule_file: dict, ids: list[str]) -> list[Citation]:
    return [Citation(**rule_file["citations"][i]) for i in ids]
