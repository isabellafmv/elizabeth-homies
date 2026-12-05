"""WP1: medical + insurance layer. Deterministic: no language model in here.

evaluate_vaccine() returns a VaccineAnswer WITHOUT the canton verdict; the API
merges in cantons.lookup.permission() to decide 'may vaccinate here'.
"""
from __future__ import annotations

from datetime import date

from contracts.models import PatientFacts, Text, Vaccine, VaccineAnswer
from engine.conditions import check_all
from engine.facts import resolve, usable
from engine.loader import citations, hard_stops, vaccine_rules
from engine.schedules import HANDLERS


NEEDED = ("due", "catch_up", "booster_due")


def _hard_stops(facts: dict) -> tuple[dict | None, list[dict], list[str], list[str]]:
    """First doctor stop that applies (or None), postpone stops that apply, facts to
    ask for every answer, facts to ask only when a dose would be given."""
    always: list[str] = []
    if_indicated: list[str] = []
    postpone: list[dict] = []
    for stop in hard_stops()["hard_stops"]:
        ok, unknown = check_all(stop["when"], facts)
        if ok and stop.get("effect", "doctor_needed") == "doctor_needed":
            return stop, [], [], []
        if ok:
            postpone.append(stop)
        ask = stop.get("ask", "always")
        if ask == "always":
            always += unknown
        elif ask == "when_indicated":
            if_indicated += unknown
    return None, postpone, always, if_indicated


def postponed(answer: VaccineAnswer) -> bool:
    """A postpone stop fired (e.g. acute illness today): the medical answer stands, but not today."""
    ids = {s["id"] for s in hard_stops()["hard_stops"] if s.get("effect") == "postpone"}
    return bool(ids & set(answer.rule_ids))


def evaluate_vaccine(v: Vaccine, patient: PatientFacts, today: date) -> VaccineAnswer:
    patient = resolve(patient, today)
    facts = patient.model_dump()
    rules = vaccine_rules(v)
    if rules is None:
        return VaccineAnswer(
            vaccine=v, status="info_missing",
            reasons=[Text(template="rules_not_built", params={"vaccine": v.value})],
        )

    # 1. Hard stops (doctor needed whatever the vaccine)
    hs = hard_stops()
    stop, postpone, missing_stop, missing_if_indicated = _hard_stops(facts)
    if stop:
        return VaccineAnswer(
            vaccine=v, status="doctor_needed", coverage=stop.get("coverage", "medical_order"),
            reasons=[Text(template=stop["reason"])],
            citations=citations(hs, stop["citations"]), rule_ids=[stop["id"]],
        )

    answer = _medical(v, patient, facts, rules, today, missing_stop)

    # 5. Checks before giving a dose: asked, and applied, only when a dose would be given.
    if answer.status in NEEDED:
        answer.missing_facts = sorted(set(answer.missing_facts) | set(missing_if_indicated))
        for p in postpone:
            answer.reasons.append(Text(template=p["reason"]))
            answer.citations += citations(hs, p["citations"])
            answer.rule_ids.append(p["id"])
    return answer


def _medical(v: Vaccine, patient: PatientFacts, facts: dict, rules: dict, today: date,
             missing_stop: list[str]) -> VaccineAnswer:
    """Indication, coverage and schedule for one vaccine, once no doctor stop applies."""
    # 2. Indication: first rule that is true wins; an unknown fact stops and asks.
    indication, missing = None, list(missing_stop)
    for rule in rules["indications"]:
        ok, unknown = check_all(rule["when"], facts)
        if ok is None:
            missing += unknown
            break
        if ok:
            indication = rule
            break
    if indication is None:
        return VaccineAnswer(
            vaccine=v, status="info_missing", missing_facts=sorted(set(missing)),
            reasons=[Text(template="need_more_facts")],
        )

    answer = VaccineAnswer(
        vaccine=v, status="not_due",
        reasons=[Text(template=indication["reason"])],
        citations=citations(rules, indication["citations"]),
        rule_ids=[indication["id"]],
        missing_facts=sorted(set(missing_stop)),
    )
    if indication["outcome"] == "check_risk_list":
        # A risk group only the pharmacist can confirm against the cited list: no verdict.
        answer.status = "info_missing"
        return answer
    if indication["outcome"] != "recommended":
        return answer

    # 3. Coverage (OKP): may differ from the recommendation (RSV: recommended, not paid).
    #    First true rule wins; an unknown fact leaves coverage 'unknown' and asks.
    for cov in rules.get("coverage", []):
        ok, unknown = check_all(cov["when"], facts)
        if ok is None:
            answer.missing_facts = sorted(set(answer.missing_facts) | set(unknown))
            break
        if ok:
            answer.coverage = cov["outcome"]
            answer.citations += citations(rules, cov["citations"])
            answer.rule_ids.append(cov["id"])
            break

    # 4. Schedule: the handler named by schedule.type (engine/schedules.py).
    sched = rules["schedule"]
    doses = sorted((h for h in patient.history if h.vaccine == v),
                   key=lambda h: (h.date is None, h.date))
    if not all(usable(h) for h in doses):
        answer.status = "info_missing"
        answer.reasons.append(Text(template="history_unclear"))
        return answer
    HANDLERS[sched.get("type", "series")](sched, rules, v, patient, doses, today, answer)
    answer.rule_ids.append(f"{v.value}.schedule.{sched.get('type', 'series')}")
    return answer
