"""Combine the medical layer (WP1) and the canton layer (WP2). No web framework
imports here, so tests and scripts can call it directly."""
from __future__ import annotations

from cantons.lookup import permission
from contracts.models import EvaluateRequest, EvaluateResponse, Vaccine, VaccineAnswer
from engine.coadmin import coadministration
from engine.config import RULES_VERSION, TODAY
from engine.evaluate import evaluate_vaccine
from sources.store import enrich

# Order in which to ask for missing facts: hard stops first.
QUESTION_ORDER = ["age", "pregnant", "immunodeficiency", "has_record", "chronic_illness",
                  "acute_illness_today", "previous_severe_reaction", "recent_injury",
                  # follow-ups, asked only when a rule needs them
                  "wound_clean_superficial", "tbe_exposure", "pcv_risk_condition",
                  "men_risk_condition", "rsv_high_risk", "rsv_very_high_risk", "birth_date"]


def answer_for(req: EvaluateRequest, v: Vaccine) -> VaccineAnswer:
    a = evaluate_vaccine(v, req.facts, req.today or TODAY)
    a.canton = permission(req.profile.canton, v, req.facts)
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
        coadministration=[
            n.model_copy(update={"citations": [enrich(c) for c in n.citations]})
            for n in coadministration(answers)
        ],
    )
