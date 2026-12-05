"""Record the real engine's answers for the three demo cases, for mock mode.

    python scripts/dump_demo_fixtures.py        # needs data/generated (make data)

Replays web/src/demo_cases.json the way web/src/App.tsx builds requests: every
combination of confirming / rejecting the booklet entries that need a decision,
then every yes/no answer to the next open question, until no question is left.
Each request goes through api.service.evaluate() and is stored under the same
key web/src/api/mock.ts computes, so mock mode can only show answers the engine
produced. A request that was not recorded gets no verdict in mock mode.

Output: web/src/api/fixtures/<case>.json (identical answers stored once), or the
folder in NAV_FIXTURES_DIR (scripts/update_data.py records into data/staging/fixtures,
with NAV_DATA_DIR=data/staging, and installs them on --promote).
Fictional demo data only; no patient data.
"""
from __future__ import annotations

import itertools
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api.service import evaluate  # noqa: E402
from contracts.models import EvaluateRequest  # noqa: E402
from engine.config import MIN_READ_CONFIDENCE, TODAY  # noqa: E402
from engine.facts import years_between  # noqa: E402

CASES = ROOT / "web" / "src" / "demo_cases.json"
WEB_FIXTURES = ROOT / "web" / "src" / "api" / "fixtures"
OUT = Path(os.environ.get("NAV_FIXTURES_DIR") or WEB_FIXTURES)
# Yes/no facts in the key, in this order (mock.ts reads the list from the fixture).
# Every yes/no fact the engine may ask (api/service.py QUESTION_ORDER without the age): a fact
# left out would give the same key after it is answered, and mock mode would ask it again forever.
KEY_FACTS = ["has_record", "pregnant", "immunodeficiency", "chronic_illness",
             "acute_illness_today", "previous_severe_reaction", "recent_injury",
             "wound_clean_superficial", "tbe_exposure", "pcv_risk_condition",
             "men_risk_condition", "rsv_high_risk", "rsv_very_high_risk"]


def request_key(req: dict) -> str:
    """Must match keyOf() in web/src/api/mock.ts."""
    f = req["facts"]
    return ";".join([
        req["profile"]["canton"],
        ",".join(sorted(req.get("vaccines") or [])),
        "" if f.get("age") is None else str(f["age"]),
        f.get("birth_date") or "",
        f.get("sex") or "unknown",
        ",".join(f"{k}={f.get(k) or 'unknown'}" for k in KEY_FACTS),
        ",".join(f"{h['vaccine']}|{h.get('date') or ''}|{1 if h.get('confirmed') else 0}" for h in f["history"]),
        req.get("today") or "",
    ])


def needs_confirmation(e: dict) -> bool:
    """Same rule as needsConfirmation() in web/src/demo.ts."""
    return (e.get("vaccine") is None or e.get("date") is None
            or e.get("confidence", 1) < MIN_READ_CONFIDENCE or bool(e.get("flags")))


def entry_for(case: dict) -> tuple[int, str | None, str]:
    """Age, birth date and sex as App.tsx fills them (lib/person.ts fillFromPerson / birthDateFor)."""
    p = case["person"]
    if p and p["confidence"] >= MIN_READ_CONFIDENCE and p["birth_date"]:
        from datetime import date
        birth = date.fromisoformat(p["birth_date"])
        sex = p["sex"] or case["sex"]
        return years_between(birth, TODAY), p["birth_date"], sex
    return case["age"], None, case["sex"]


def replay(case: dict) -> dict:
    age, birth_date, sex = entry_for(case)
    pending = [i for i, e in enumerate(case["booklet"]) if needs_confirmation(e)]
    answers: list[dict] = []
    notes: list[dict] = []  # co-administration notes, stored once like the answers
    index: dict[str, int] = {}
    note_index: dict[str, int] = {}
    plan: list[dict] = []  # patient timeline items, stored once like the answers
    plan_index: dict[str, int] = {}
    states: dict[str, dict] = {}

    def store(a: dict, into: list[dict] = answers, seen: dict[str, int] = index) -> int:
        k = json.dumps(a, sort_keys=True, ensure_ascii=False)
        if k not in seen:
            seen[k] = len(into)
            into.append(a)
        return seen[k]

    for decisions in itertools.product(("confirmed", "rejected"), repeat=len(pending)):
        decided = dict(zip(pending, decisions))
        history = [
            {**e, "confirmed": decided.get(i) == "confirmed" or bool(e.get("confirmed"))}
            for i, e in enumerate(case["booklet"]) if decided.get(i) != "rejected"
        ]
        queue = [{"has_record": case["hasRecord"]}]
        while queue:
            yes_no = queue.pop()
            req = {
                "profile": {"canton": case["canton"], "language": case["lang"]},
                "facts": {**yes_no, "age": age, "birth_date": birth_date,
                          "sex": "unknown" if sex == "x" else sex, "history": history},
                "vaccines": case["vaccines"] or None,
                "today": TODAY.isoformat(),
            }
            key = request_key(req)
            if key in states:
                continue
            res = evaluate(EvaluateRequest(**req)).model_dump(mode="json")
            states[key] = {"answers": [store(a) for a in res["answers"]],
                           "next_questions": res["next_questions"],
                           "coadministration": [store(n, notes, note_index) for n in res["coadministration"]],
                           "plan": [store(p, plan, plan_index) for p in res["plan"]]}
            if res["next_questions"]:
                q = res["next_questions"][0]
                queue += [{**yes_no, q: "yes"}, {**yes_no, q: "no"}]
    return {"key_facts": KEY_FACTS, "rules_version": res["rules_version"],
            "states": states, "answers": answers, "notes": notes, "plan": plan}


def main(out: Path = OUT) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for case in json.loads(CASES.read_text()):
        fx = replay(case)
        path = out / f"{case['id']}.json"
        path.write_text(json.dumps(fx, ensure_ascii=False, separators=(",", ":")) + "\n")
        print(f"{path}: {len(fx['states'])} requests, {len(fx['answers'])} distinct answers")


if __name__ == "__main__":
    main()
