"""Combine the medical layer (WP1) and the canton layer (WP2). No web framework
imports here, so tests and scripts can call it directly."""
from __future__ import annotations

from cantons.lookup import assess
from contracts.models import EvaluateRequest, EvaluateResponse, Vaccine, VaccineAnswer
from engine.coadmin import coadministration, pair
from engine.config import RULES_VERSION, TODAY
from engine.evaluate import NEEDED, evaluate_vaccine, postponed
from engine.facts import resolve
from engine.plan import upcoming
from engine.patient_info import patient_info
from sources.store import data_version, enrich

# Order in which to ask for missing facts: hard stops first, then follow-ups that
# a rule asks for only when it needs them. Yes/no questions only: birth_date and
# sex are typed in on the entry screen; an answer that needs the exact birth date
# lists 'birth_date' in its missing_facts.
QUESTION_ORDER = ["age", "pregnant", "immunodeficiency", "has_record", "previous_severe_reaction",
                  "acute_illness_today", "chronic_illness", "recent_injury",
                  "wound_clean_superficial", "tbe_exposure", "pcv_risk_condition",
                  "men_risk_condition", "rsv_high_risk", "rsv_very_high_risk"]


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
    # Never say 'yes' while a hard-stop question (pregnancy, immunity, record) is open,
    # or while a postpone stop (acute illness today) holds.
    a.may_vaccinate_here = (
        a.status in NEEDED
        and a.canton.permission == "allowed"
        and not a.missing_facts
        and not postponed(a)
    )
    a.citations = _unique(a.citations)
    # Patient sheet text (benefit, side effects): per vaccine, never per patient.
    a.patient_info = [p.model_copy(update={"citations": [enrich(c) for c in p.citations]})
                      for p in patient_info(v)]
    if a.coverage_note:
        a.coverage_note.citations = _unique(a.coverage_note.citations)
    return a


def _unique(cites):
    seen, out = set(), []
    for c in cites:
        key = (c.doc_id, c.page, c.quote)
        if key not in seen:
            seen.add(key)
            out.append(enrich(c))
    return out


def _coadmin_on_cards(answers: list[VaccineAnswer], notes) -> None:
    """Each same-visit note also goes on the cards of both vaccines (the UI shows
    reasons per card), naming the other vaccine."""
    by_vaccine = {a.vaccine: a for a in answers}
    for n in notes:
        for v in n.vaccines:
            other = next(o for o in n.vaccines if o != v)
            card = by_vaccine[v]
            card.reasons.append(n.reason.model_copy(update={"params": {**n.reason.params, "other": other.value}}))
            card.rule_ids.append(pair(v, other)[0])
            card.citations = _unique([*card.citations, *n.citations])


def evaluate(req: EvaluateRequest) -> EvaluateResponse:
    answers = [answer_for(req, v) for v in (req.vaccines or list(Vaccine))]
    notes = [n.model_copy(update={"citations": [enrich(c) for c in n.citations]})
             for n in coadministration(answers)]
    _coadmin_on_cards(answers, notes)
    missing = {f for a in answers for f in a.missing_facts}
    # The patient's next vaccinations: medical rules only (never the canton), each with its source.
    plan = [p.model_copy(update={"citations": [enrich(c) for c in p.citations]})
            for p in upcoming(answers, resolve(req.facts, req.today or TODAY), req.today or TODAY)]
    return EvaluateResponse(
        answers=answers,
        next_questions=[f for f in QUESTION_ORDER if f in missing],
        rules_version=RULES_VERSION,
        data_version=data_version(),
        coadministration=notes,
        plan=plan,
    )
