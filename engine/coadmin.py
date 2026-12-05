"""WP1: may vaccines that are due now be given at the same visit?

Deterministic lookup in rules/_coadministration.yaml: a listed pair gives its
cited outcome; an unlisted pair gives outcome 'unknown' with 'coadmin_unknown'
("I don't know, check the product information"), never a yes.
"""
from __future__ import annotations

from itertools import combinations

from contracts.models import Citation, CoadminNote, Text, Vaccine, VaccineAnswer
from engine.loader import citations, coadmin_rules

ACTIONABLE = ("due", "catch_up", "booster_due")


def pair(a: Vaccine, b: Vaccine) -> tuple[str, str, Text, list[Citation]]:
    """(rule id, outcome, reason, citations) for giving `a` together with `b`."""
    rules = coadmin_rules()
    for p in rules["pairs"]:
        if {a.value, b.value} == set(p["vaccines"]):
            return p["id"], p["outcome"], Text(template=p["reason"]), citations(rules, p["citations"])
    ids = "+".join(sorted((a.value, b.value)))
    return f"coadmin.{ids}.unknown", "unknown", Text(template="coadmin_unknown"), []


def coadministration(answers: list[VaccineAnswer]) -> list[CoadminNote]:
    """One note per pair of vaccines that are both due at this visit."""
    due = [a.vaccine for a in answers if a.status in ACTIONABLE]
    notes = []
    for a, b in combinations(due, 2):
        _, outcome, reason, cites = pair(a, b)
        notes.append(CoadminNote(vaccines=[a, b], outcome=outcome, reason=reason, citations=cites))
    return notes
