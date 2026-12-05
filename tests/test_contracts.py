"""The hand-written contract examples must stay valid against the models.
Runs without the data pack."""
import json
from pathlib import Path

from contracts.models import BookletRead, EvaluateRequest, EvaluateResponse, PatientFacts, PharmacyProfile

EX = Path(__file__).resolve().parents[1] / "contracts" / "examples"


def load(name):
    return json.loads((EX / name).read_text())


def test_examples_validate():
    PharmacyProfile(**load("pharmacy_profile.json"))
    PatientFacts(**load("patient_facts.json"))
    EvaluateRequest(**load("evaluate_request.json"))
    EvaluateResponse(**load("evaluate_response.json"))
    BookletRead(**load("booklet_read.json"))


def test_read_confidence_threshold_is_shared_with_the_web():
    """One threshold: engine/config.py, mirrored once in web/src/lib/constants.ts."""
    import re

    from engine.config import MIN_READ_CONFIDENCE
    ts = (EX.parents[1] / "web" / "src" / "lib" / "constants.ts").read_text(encoding="utf-8-sig")
    assert float(re.search(r"MIN_READ_CONFIDENCE = ([\d.]+)", ts).group(1)) == MIN_READ_CONFIDENCE


def test_birth_date_beats_age_and_flags_need_confirmation():
    import datetime as dt

    from contracts.models import HistoryEntry
    from engine.facts import resolve, usable
    today = dt.date(2026, 12, 5)
    p = resolve(PatientFacts(age=60, birth_date=dt.date(1959, 8, 2)), today)
    assert p.age == 67
    assert resolve(PatientFacts(birth_date=dt.date(2027, 1, 1)), today).age is None
    assert resolve(PatientFacts(age=60), today).age == 60
    h = HistoryEntry(vaccine="dtp", date=dt.date(2004, 9, 7), confidence=0.95)
    assert usable(h)
    assert not usable(h.model_copy(update={"flags": ["wrong_page"]}))
    assert usable(h.model_copy(update={"flags": ["wrong_page"], "confirmed": True}))
    assert not usable(h.model_copy(update={"confidence": 0.5}))
