"""Facts as the rules see them: age derived from birth_date, usable history entries.

Used by the engine and the canton layer, so both read a booklet entry the same way.
"""
from __future__ import annotations

from datetime import date

from contracts.models import HistoryEntry, PatientFacts
from engine.config import MIN_READ_CONFIDENCE


def years_between(start: date, end: date) -> int:
    """Full years from start to end (age on `end` for someone born on `start`)."""
    return end.year - start.year - ((end.month, end.day) < (start.month, start.day))


def resolve(patient: PatientFacts, today: date) -> PatientFacts:
    """birth_date wins over a typed-in age. A birth date after today is unusable: age unknown."""
    if patient.birth_date is None:
        return patient
    age = years_between(patient.birth_date, today) if patient.birth_date <= today else None
    return patient.model_copy(update={"age": age})


def usable(h: HistoryEntry) -> bool:
    """A dose counts if its date was read, and it was read with certainty or confirmed."""
    if h.date is None:
        return False
    return h.confirmed or (h.confidence >= MIN_READ_CONFIDENCE and not h.flags)
