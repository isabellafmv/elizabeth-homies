"""Combine the medical layer (WP1) and the canton layer (WP2). No web framework
imports here, so tests and scripts can call it directly."""
from __future__ import annotations

from cantons.lookup import assess
from contracts.models import EvaluateRequest, EvaluateResponse, Vaccine, VaccineAnswer
from engine.config import RULES_VERSION, TODAY
from engine.evaluate import evaluate_vaccine
from engine.facts import resolve
from sources.store import enrich

# Order in which to ask for missing facts: hard stops first.
QUESTION_ORDER = ["age", "pregnant", "immunodeficiency", "has_record", "chronic_illness",
                  "acute_illness_today", "previous_severe_reaction", "recent_injury"]


def answer_for(req: EvaluateRequest, v: Vaccine) -> VaccineAnswer:
    today = req.today or TODAY
    facts = resolve(req.facts, today)  # age from birth_date, the same for both layers
    a = evaluate_vaccine(v, facts, today)
    # The canton is the PHARMACY's (profile), never the patient's.
    cv = assess(req.profile.canton, v, facts)
    a.canton = cv.result
    a.reasons += cv.reasons
    a.citations += [cv.result.citation, *cv.citations]
    a.missing_facts = sorted(set(a.missing_facts) | set(cv.missing_facts))
    a.rule_ids += cv.rule_ids
    # Never say 'yes' while a hard-stop question (pregnancy, immunity, record) is open.
    a.may_vaccinate_here = (
        a.status in ("due", "catch_up", "booster_due")
        and a.canton.permission == "allowed"
        and not a.missing_facts
    )
    seen, cites = set(), []
    for c in a.citations:
        key = (c.doc_id, c.page, c.quote)
        if key not in seen:
            seen.add(key)
            cites.append(enrich(c))
    a.citations = cites
    return a


def evaluate(req: EvaluateRequest) -> EvaluateResponse:
    answers = [answer_for(req, v) for v in (req.vaccines or list(Vaccine))]
    missing = {f for a in answers for f in a.missing_facts}
    return EvaluateResponse(
        answers=answers,
        next_questions=[f for f in QUESTION_ORDER if f in missing],
        rules_version=RULES_VERSION,
    )
