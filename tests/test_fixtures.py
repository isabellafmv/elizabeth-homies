"""Mock mode shows only what the engine produces (web/src/api/mock.ts).

1. The recorded fixtures equal what the engine answers today: after a rule change,
   run `python scripts/dump_demo_fixtures.py`.
2. The web app and the recorder compute the same key for a request."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.dump_demo_fixtures import CASES, KEY_FACTS, OUT, replay, request_key

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("case", json.loads(CASES.read_text()), ids=lambda c: c["id"])
def test_fixtures_are_current(case):
    recorded = json.loads((OUT / f"{case['id']}.json").read_text())
    assert recorded == json.loads(json.dumps(replay(case))), \
        "fixtures out of date: run python scripts/dump_demo_fixtures.py"


REQUESTS = [
    {"profile": {"canton": "NE", "language": "fr"}, "vaccines": None, "today": "2026-12-05",
     "facts": {"age": 67, "birth_date": "1959-08-02", "sex": "m", "has_record": "yes", "pregnant": "no",
               "history": [{"vaccine": "dtp", "date": "1977-01-01", "confirmed": True},
                           {"vaccine": "covid19", "date": "2025-11-03", "confirmed": False}]}},
    {"profile": {"canton": "ZH"}, "vaccines": ["influenza", "herpes_zoster"], "today": "2026-12-05",
     "facts": {"age": 55, "birth_date": None, "sex": "unknown", "has_record": "yes", "history": []}},
]


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_web_key_matches_recorder():
    script = (
        "import { keyOf } from './web/src/api/fixtureKey.ts';"
        "const [reqs, facts] = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "console.log(JSON.stringify(reqs.map((r) => keyOf(r, facts))));"
    ).replace("require('fs')", "(await import('node:fs'))")
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, check=True,
                         input=json.dumps([REQUESTS, KEY_FACTS]), capture_output=True, text=True)
    assert json.loads(out.stdout) == [request_key(r) for r in REQUESTS]
