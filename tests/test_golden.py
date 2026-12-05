"""Golden cases: input facts + expected answer, one YAML file per case.
Only the fields listed under 'expect' are checked, so cases stay short.

Paths are dotted (`canton.permission`); a path through a list maps over it, so
`reasons.template` is the list of template ids. `{contains: x}` checks that a
list holds x, `{excludes: x}` that it does not. An optional top-level
`expect_coadministration` lists `{vaccines, outcome}` notes the response must hold.

The whole request goes through api.service.evaluate(), as in the app, so answers
that depend on other vaccines (co-administration) are checked too."""
from pathlib import Path

import pytest
import yaml

from api.service import evaluate
from contracts.models import EvaluateRequest, Vaccine

CASES = sorted((Path(__file__).parent / "golden").glob("*.yaml"))


@pytest.mark.parametrize("path", CASES, ids=[p.stem for p in CASES])
def test_golden(path):
    case = yaml.safe_load(path.read_text())
    req = EvaluateRequest(**case["request"])
    res = evaluate(req)
    answers = {a.vaccine: a for a in res.answers}
    notes = [{"vaccines": sorted(v.value for v in n.vaccines), "outcome": n.outcome} for n in res.coadministration]
    for want in case.get("expect_coadministration", []):
        want = {"vaccines": sorted(want["vaccines"]), "outcome": want["outcome"]}
        assert want in notes, f"{path.stem} coadministration: {want!r} not in {notes!r}"
    for vaccine, expected in case["expect"].items():
        got = answers[Vaccine(vaccine)].model_dump(mode="json")
        for field, value in expected.items():
            actual = got
            for part in field.split("."):
                actual = [x[part] for x in actual] if isinstance(actual, list) else actual[part]
            where = f"{path.stem} {vaccine}.{field}"
            if isinstance(value, dict) and "contains" in value:
                assert value["contains"] in actual, f"{where}: {value['contains']!r} not in {actual!r}"
            elif isinstance(value, dict) and "excludes" in value:
                assert value["excludes"] not in actual, f"{where}: {value['excludes']!r} in {actual!r}"
            else:
                assert actual == value, f"{where}: expected {value!r}, got {actual!r}"
