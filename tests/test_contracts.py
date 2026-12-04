"""The hand-written contract examples must stay valid against the models.
Runs without the data pack."""
import json
from pathlib import Path

from contracts.models import EvaluateRequest, EvaluateResponse, PatientFacts, PharmacyProfile

EX = Path(__file__).resolve().parents[1] / "contracts" / "examples"


def load(name):
    return json.loads((EX / name).read_text())


def test_examples_validate():
    PharmacyProfile(**load("pharmacy_profile.json"))
    PatientFacts(**load("patient_facts.json"))
    EvaluateRequest(**load("evaluate_request.json"))
    EvaluateResponse(**load("evaluate_response.json"))
