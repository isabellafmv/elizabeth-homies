"""WP1: may vaccines that are due now be given at the same visit?

Deterministic lookup in rules/_coadministration.yaml: a listed pair gives its
cited outcome; any other pair of non-live vaccines the general rule (D01 p.43);
anything else 'unknown' with 'coadmin_unknown' ("I don't know, check the
product information"), never a yes.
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
    gen = rules.get("general")
    if gen and {a.value, b.value} <= set(gen["non_live"]):
        # General rule for non-live vaccines (D01 p.43); the specific pairs above win.
        return gen["id"], gen["outcome"], Text(template=gen["reason"]), citations(rules, gen["citations"])
    ids = "+".join(sorted((a.value, b.value)))
    return f"coadmin.{ids}.unknown", "unknown", Text(template="coadmin_unknown"), []


def sourced_pairs() -> list[CoadminNote]:
    """Every pair a source names, with its outcome (for 'what can I give together?')."""
    rules = coadmin_rules()
    return [CoadminNote(vaccines=[Vaccine(v) for v in p["vaccines"]], outcome=p["outcome"],
                        reason=Text(template=p["reason"]), citations=citations(rules, p["citations"]))
            for p in rules["pairs"]]


def notes_for(vaccines: list[Vaccine]) -> list[CoadminNote]:
    """One note per pair of the given vaccines: sourced outcome, or 'unknown'."""
    notes = []
    for a, b in combinations(dict.fromkeys(vaccines), 2):
        _, outcome, reason, cites = pair(a, b)
        notes.append(CoadminNote(vaccines=[a, b], outcome=outcome, reason=reason, citations=cites))
    return notes


def coadministration(answers: list[VaccineAnswer]) -> list[CoadminNote]:
    """One note per pair of vaccines that are both due at this visit."""
    return notes_for([a.vaccine for a in answers if a.status in ACTIONABLE])
