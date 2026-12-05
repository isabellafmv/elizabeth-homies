"""WP1: may vaccines that are due now be given at the same visit?

Only pairs listed in rules/_coadministration.yaml, each with its source. A pair
that is not listed is not reported: the UI says 'check the product information'.
"""
from __future__ import annotations

from contracts.models import CoadminNote, Text, Vaccine, VaccineAnswer
from engine.loader import citations, coadmin_rules

ACTIONABLE = ("due", "catch_up", "booster_due")


def coadministration(answers: list[VaccineAnswer]) -> list[CoadminNote]:
    due = {a.vaccine for a in answers if a.status in ACTIONABLE}
    rules = coadmin_rules()
    notes = []
    for pair in rules["pairs"]:
        vaccines = [Vaccine(v) for v in pair["vaccines"]]
        if all(v in due for v in vaccines):
            notes.append(CoadminNote(
                vaccines=vaccines, outcome=pair["outcome"],
                reason=Text(template=pair["reason"]),
                citations=citations(rules, pair["citations"]),
            ))
    return notes
