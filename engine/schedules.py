"""Schedule types. A rule file picks one with `schedule.type`; no general rule language.

- series          N doses with fixed intervals (herpes zoster, RSV, pneumococcal).
                  Optional `codes:` says how an earlier dose counts by its vaccine_code
                  (PCV13 vs PCV20 vs PPV23); a dose without a code makes the rule ask.
- booster_by_age  the age AT the last dose picks the interval to the next booster (dT).
- seasonal        one dose per season; the season starts on a cited date (influenza, COVID-19).

Each handler fills status, next_date, calculation (calc_* template ids only),
citations, reasons and missing_facts on the answer. Unknown -> ask, never guess.
"""
from __future__ import annotations

from datetime import date, timedelta

from contracts.models import HistoryEntry, PatientFacts, Text, Vaccine, VaccineAnswer
from engine.dates import add_months
from engine.facts import usable, years_between
from engine.loader import citations


def _t(template: str, **params) -> Text:
    return Text(template=template, params=params)


def _cite(answer: VaccineAnswer, rules: dict, *ids: str | None) -> None:
    answer.citations += citations(rules, [i for i in ids if i])


def _ask(answer: VaccineAnswer, reason: Text, *facts: str) -> None:
    answer.status = "info_missing"
    answer.next_date = None
    answer.reasons.append(reason)
    answer.missing_facts = sorted(set(answer.missing_facts) | set(facts))


def age_at(patient: PatientFacts, when: date, today: date) -> tuple[int, int] | None:
    """Age at a past date as (lowest, highest) possible. Exact with birth_date;
    from a typed-in age the birthday is unknown, so it can be one year less."""
    if patient.birth_date is not None:
        a = years_between(patient.birth_date, when)
        return a, a
    if patient.age is None:
        return None
    latest_birth = add_months(today, -12 * patient.age)              # birthday is today
    earliest_birth = add_months(today, -12 * (patient.age + 1)) + timedelta(days=1)  # birthday tomorrow
    return years_between(latest_birth, when), years_between(earliest_birth, when)


def _age_text(ages: tuple[int, int]) -> str | int:
    lo, hi = sorted(ages)
    return lo if lo == hi else f"{lo}–{hi}"


# --- series -------------------------------------------------------------------

def _series_by_code(sched, rules, doses, patient, today, answer, calc) -> None:
    """Earlier doses of different types (D01 p.16 for pneumococcal). Every dose needs a code."""
    codes = sched["codes"]
    complete, top_up = False, []
    for h in doses:
        rule = codes.get(h.vaccine_code or "")
        if rule is None:  # no code read, or a type the source does not name
            answer.calculation = calc
            _ask(answer, _t("history_type_unclear", date=h.date.isoformat()))
            return
        calc.append(_t("calc_dose_type", date=h.date.isoformat(), code=h.vaccine_code))
        _cite(answer, rules, rule["citation"])
        if "counts_from_age" in rule:
            ages = age_at(patient, h.date, today)
            if ages is None or min(ages) < rule["counts_from_age"] <= max(ages):
                answer.calculation = calc
                _ask(answer, _t("history_age_at_dose_unclear", date=h.date.isoformat()), "birth_date")
                return
            if max(ages) < rule["counts_from_age"]:  # the source only covers a dose from this age on
                answer.calculation = calc
                _ask(answer, _t("history_dose_before_age", date=h.date.isoformat(), age=rule["counts_from_age"]))
                return
            complete = True
        else:
            top_up.append((h, rule["then_one_more_after_months"]))
    if complete:
        answer.status = "not_due"
        calc.append(_t("calc_series_complete"))
    else:
        h, months = top_up[-1]
        nxt = add_months(h.date, months)
        calc += [_t("calc_add_interval", months=months), _t("calc_next_date", date=nxt.isoformat())]
        answer.next_date = max(nxt, today)
        answer.status = "due" if nxt <= today else "not_due"
    answer.calculation = calc


def series(sched, rules, v, patient, doses, today, answer) -> None:
    given = len(doses)
    calc = [_t("calc_doses_found", n=given, needed=sched["doses"])]
    if given == 0:
        answer.status, answer.next_date = "due", today
        calc.append(_t("calc_start_now", date=today.isoformat()))
        _cite(answer, rules, sched.get("citation"))
    elif sched.get("codes"):
        _series_by_code(sched, rules, doses, patient, today, answer, calc)
        return
    elif given >= sched["doses"]:
        answer.status = "not_due"
        calc.append(_t("calc_series_complete"))
    else:
        last = doses[-1].date
        months = sched["intervals_months"][given - 1]
        nxt = add_months(last, months)
        calc += [
            _t("calc_last_dose", date=last.isoformat(), dose=given),
            _t("calc_add_interval", months=months),
            _t("calc_next_date", date=nxt.isoformat()),
        ]
        answer.next_date = max(nxt, today)
        answer.status = "catch_up" if nxt <= today else "not_due"
        _cite(answer, rules, sched.get("citation"))
    answer.calculation = calc


# --- booster_by_age -------------------------------------------------------------

def _band(bands: list[dict], age: int) -> dict:
    return next(b for b in bands if b.get("from", 0) <= age < b.get("below", 200))


def booster_by_age(sched, rules, v, patient, doses, today, answer) -> None:
    calc = [_t("calc_doses_counted", n=len(doses))]
    if len(doses) < sched["min_doses"]:
        # Primary immunisation not documented: catch-up needs a medical assessment.
        answer.status, answer.coverage, answer.next_date = "doctor_needed", "medical_order", None
        answer.reasons.append(_t(sched["min_doses_reason"]))
        calc.append(_t("calc_min_doses", n=sched["min_doses"]))
        _cite(answer, rules, *sched["min_doses_citations"])
        answer.calculation = calc
        return

    last: HistoryEntry = doses[-1]
    ages = age_at(patient, last.date, today)
    if ages is None:
        answer.calculation = calc
        _ask(answer, _t("need_more_facts"), "age")
        return
    calc.append(_t("calc_last_dose_age", date=last.date.isoformat(), age=_age_text(ages)))
    lo_band, hi_band = _band(sched["bands"], min(ages)), _band(sched["bands"], max(ages))
    if lo_band is not hi_band:  # born before or after the dose's anniversary: it matters here
        answer.calculation = calc
        _ask(answer, _t("history_age_at_dose_unclear", date=last.date.isoformat()), "birth_date")
        return
    band = lo_band
    _cite(answer, rules, sched.get("age_rule_citation"), band["citation"])

    if "every_years" in band:
        nxt = add_months(last.date, 12 * band["every_years"])
        calc.append(_t("calc_booster_every", years=band["every_years"]))
    else:  # next booster at a fixed age: needs the birthday
        if patient.birth_date is None:
            answer.calculation = calc
            _ask(answer, _t("history_age_at_dose_unclear", date=last.date.isoformat()), "birth_date")
            return
        nxt = add_months(patient.birth_date, 12 * band["next_at_age"])
        calc.append(_t("calc_booster_at_age", age=band["next_at_age"]))

    if nxt <= today:
        answer.status, answer.next_date = "booster_due", today
        calc.append(_t("calc_due_since", date=nxt.isoformat()))
    else:
        answer.status, answer.next_date = "not_due", nxt
        calc.append(_t("calc_next_date", date=nxt.isoformat()))
    answer.calculation = calc


# --- seasonal -----------------------------------------------------------------

def season_start(sched: dict, today: date) -> date:
    m, d = sched["season_start"]["month"], sched["season_start"]["day"]
    start = date(today.year, m, d)
    return start if today >= start else date(today.year - 1, m, d)


def seasonal(sched, rules, v, patient, doses, today, answer) -> None:
    start = season_start(sched, today)
    calc = [_t("calc_season_start", date=start.isoformat())]
    _cite(answer, rules, sched["citation"])
    if not doses:
        answer.status, answer.next_date = "due", today
        calc.append(_t("calc_none_recorded"))
        answer.calculation = calc
        return

    last = doses[-1].date
    calc.append(_t("calc_last_seasonal_dose", date=last.isoformat()))
    next_season = date(start.year + 1, start.month, start.day)
    earliest = today
    if sched.get("min_interval_months"):
        earliest = max(today, add_months(last, sched["min_interval_months"]))

    if last >= start:
        answer.status = "not_due"
        answer.next_date = max(next_season, earliest)
        calc += [_t("calc_dose_this_season"), _t("calc_next_date", date=answer.next_date.isoformat())]
    elif last >= start - timedelta(days=sched.get("ask_window_days", 0)):
        # Given shortly before the cited start: may already be this season's dose. Ask.
        answer.calculation = calc
        _ask(answer, _t("seasonal_dose_near_start", date=last.isoformat()))
        return
    elif earliest > today:
        answer.status, answer.next_date = "not_due", earliest
        calc += [_t("calc_interval_min_months", months=sched["min_interval_months"]),
                 _t("calc_next_date", date=earliest.isoformat())]
        _cite(answer, rules, sched.get("min_interval_citation"))
    else:
        answer.status, answer.next_date = "due", today
        calc.append(_t("calc_flu_new_season" if v == Vaccine.influenza else "calc_new_season"))
        _cite(answer, rules, sched.get("min_interval_citation"))
    answer.calculation = calc


HANDLERS = {"series": series, "booster_by_age": booster_by_age, "seasonal": seasonal}
