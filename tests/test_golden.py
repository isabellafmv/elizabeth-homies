"""Golden cases: input facts + expected answer, one YAML file per case.
Only the fields listed under 'expect' are checked, so cases stay short."""
from pathlib import Path

import pytest
import yaml

from api.service import answer_for
from contracts.models import EvaluateRequest, Vaccine

CASES = sorted((Path(__file__).parent / "golden").glob("*.yaml"))


@pytest.mark.parametrize("path", CASES, ids=[p.stem for p in CASES])
def test_golden(path):
    case = yaml.safe_load(path.read_text())
    req = EvaluateRequest(**case["request"])
    for vaccine, expected in case["expect"].items():
        a = answer_for(req, Vaccine(vaccine))
        got = a.model_dump(mode="json")
        for field, value in expected.items():
            actual = got
            for part in field.split("."):
                actual = actual[part]
            assert actual == value, f"{path.stem} {vaccine}.{field}: expected {value!r}, got {actual!r}"
