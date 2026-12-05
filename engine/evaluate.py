"""WP1: medical + insurance layer. Deterministic: no language model in here.

evaluate_vaccine() returns a VaccineAnswer WITHOUT the canton verdict; the API
merges in cantons.lookup.permission() to decide 'may vaccinate here'.
"""
from __future__ import annotations

from datetime import date

from contracts.models import PatientFacts, Text, Vaccine, VaccineAnswer
from engine.conditions import check_all
from engine.dates import add_months
from engine.facts import resolve, usable
from engine.loader import citations, hard_stops, vaccine_rules


def _hard_stop(facts: dict) -> tuple[dict | None, list[str]]:
    hs = hard_stops()
    missing: list[str] = []
    for stop in hs["hard_stops"]:
        ok, unknown = check_all(stop["when"], facts)
        if ok:
            return stop, []
        missing += unknown
    return None, missing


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
    stop, missing_stop = _hard_stop(facts)
    if stop:
        hs = hard_stops()
        return VaccineAnswer(
            vaccine=v, status="doctor_needed", coverage="medical_order",
            reasons=[Text(template=stop["reason"])],
            citations=citations(hs, stop["citations"]), rule_ids=[stop["id"]],
        )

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
    if indication["outcome"] != "recommended":
        return answer

    # 3. Coverage (OKP)
    answer.coverage = "not_covered"
    for cov in rules.get("coverage", []):
        ok, _ = check_all(cov["when"], facts)
        if ok:
            answer.coverage = cov["outcome"]
            answer.citations += citations(rules, cov["citations"])
            answer.rule_ids.append(cov["id"])
            break

    # 4. Schedule: count doses, compute the next date, keep every step for 'Show calculation'
    sched = rules["schedule"]
    doses = sorted(
        (h for h in patient.history if h.vaccine == v),
        key=lambda h: (h.date is None, h.date),
    )
    if not all(usable(h) for h in doses):
        answer.status = "info_missing"
        answer.reasons.append(Text(template="history_unclear"))
        return answer

    given = len(doses)
    calc = [Text(template="calc_doses_found", params={"n": given, "needed": sched["doses"]})]
    if given == 0:
        answer.status, answer.next_date = "due", today
        calc.append(Text(template="calc_start_now", params={"date": today.isoformat()}))
    elif given >= sched["doses"]:
        answer.status = "not_due"
        calc.append(Text(template="calc_series_complete"))
    else:
        last = doses[-1].date
        months = sched["intervals_months"][given - 1]
        nxt = add_months(last, months)
        calc += [
            Text(template="calc_last_dose", params={"date": last.isoformat(), "dose": given}),
            Text(template="calc_add_interval", params={"months": months}),
            Text(template="calc_next_date", params={"date": nxt.isoformat()}),
        ]
        answer.next_date = max(nxt, today)
        answer.status = "catch_up" if nxt <= today else "not_due"
        if sched.get("citation"):
            answer.citations += citations(rules, [sched["citation"]])
    answer.calculation = calc
    return answer
