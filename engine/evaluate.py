"""WP1: medical + insurance layer. Deterministic: no language model in here.

evaluate_vaccine() returns a VaccineAnswer WITHOUT the canton verdict; the API
merges in cantons.lookup.permission() to decide 'may vaccinate here'.

Flow: hard stops -> indications (first true wins, unknown fact stops and asks)
-> coverage -> schedule. The schedule has a `type` in the rule file:
  series    fixed number of doses with intervals, optional booster every N years
  seasonal  one dose per season (influenza, COVID-19), optional minimum gap
  booster   booster whose interval depends on the age at the last dose (dT)
  multi     several series under one vaccine (meningococcal ACWY + B); each
            booklet entry is assigned to a series by its product name
An indication may carry its own `schedule` (e.g. risk groups), else the
vaccine's default `schedule` is used. A `series` may count earlier doses by
type (`codes`, pneumococcal): every dose then needs HistoryEntry.vaccine_code.

Hard stops (rules/_hard_stops.yaml) either need a doctor (the answer stops there)
or postpone (acute illness: the medical answer stands, but not today). A stop's
`ask` says whether its unknown fact is asked always, only when a dose would be
given, or never.
Every schedule step is a calc_* template, shown under 'Show calculation'.
Every answer also gets a coverage_note: its OKP coverage as one template sentence
with the passages of the rule that decided it (rules/_coverage.yaml).
"""
from __future__ import annotations

import re

from datetime import date

from contracts.models import Citation, Coverage, CoverageNote, HistoryEntry, PatientFacts, Text, Vaccine, VaccineAnswer
from engine.conditions import check, check_all
from engine.config import MIN_READ_CONFIDENCE
from engine.dates import add_months, add_years, age_at, full_years
from engine.facts import resolve
from engine.loader import citations, coverage_rules, hard_stops, vaccine_rules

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


def _set_coverage(a: VaccineAnswer, outcome: Coverage, cites: list[Citation]) -> None:
    """Set the answer's coverage and say why, with the passages of the rule that decided it."""
    rules = coverage_rules()
    o = rules["outcomes"][outcome]
    a.coverage = outcome
    a.coverage_note = CoverageNote(reason=Text(template=o["reason"]),
                                   citations=[*citations(rules, o.get("citations", [])), *cites])


def postponed(answer: VaccineAnswer) -> bool:
    """A postpone stop fired (e.g. acute illness today): the medical answer stands, but not today."""
    ids = {s["id"] for s in hard_stops()["hard_stops"] if s.get("effect") == "postpone"}
    return bool(ids & set(answer.rule_ids))


def _product_key(p: str | None) -> str:
    return (p or "").replace("®", "").strip().lower()


def _doses(patient: PatientFacts, v: Vaccine, sched: dict, calc: list[Text]) -> list[HistoryEntry]:
    """History entries that count as doses of this schedule, oldest first, undated last."""
    ignore = {_product_key(p) for p in sched.get("ignore_products", [])}
    doses = []
    for h in patient.history:
        if h.vaccine != v:
            continue
        if _product_key(h.product) in ignore:
            # e.g. Zostavax (live) does not count as a dose of the recombinant series.
            calc.append(Text(template="calc_product_not_counted", params={"product": h.product}))
            continue
        doses.append(h)
    return sorted(doses, key=lambda h: (h.date is None, h.date))


def _unclear(h: HistoryEntry, allow_undated: bool = False) -> bool:
    """Read without certainty, or flagged by the reader (e.g. wrong page), and not
    confirmed by the pharmacist: the entry does not count, the answer asks."""
    if (h.confidence < MIN_READ_CONFIDENCE or h.flags) and not h.confirmed:
        return True
    if h.date is None:
        return not (allow_undated and h.confirmed)
    return False


def _history_unclear(a: VaccineAnswer) -> None:
    a.status, a.next_date = "info_missing", None
    a.reasons.append(Text(template="history_unclear"))


def _add_missing(a: VaccineAnswer, fact: str) -> None:
    a.missing_facts = sorted(set(a.missing_facts) | {fact})


def _band(bands: list[dict], age: int) -> dict | None:
    for b in bands:
        if age >= b["from_age"] and ("to_age" not in b or age <= b["to_age"]):
            return b
    return None


def _ages_at(patient: PatientFacts, d: date, today: date) -> tuple[int, int]:
    """Age at a past date: exact with birth_date, else one of two values."""
    if patient.birth_date:
        a = full_years(patient.birth_date, d)
        return a, a
    return age_at(d, patient.age, today)


def evaluate_vaccine(v: Vaccine, patient: PatientFacts, today: date) -> VaccineAnswer:
    answer = _evaluate(v, resolve(patient, today), today)  # birth_date wins over a typed-in age
    if answer.coverage_note is None:
        # Nothing decided the coverage (no recommendation, facts missing): say it is open.
        _set_coverage(answer, answer.coverage, [])
    return answer


def _evaluate(v: Vaccine, patient: PatientFacts, today: date) -> VaccineAnswer:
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
        answer = VaccineAnswer(
            vaccine=v, status="doctor_needed",
            reasons=[Text(template=stop["reason"])],
            citations=citations(hs, stop["citations"]), rule_ids=[stop["id"]],
        )
        _set_coverage(answer, stop.get("coverage", "medical_order"), citations(hs, stop["citations"]))
        return answer
    answer = _medical(v, patient, facts, rules, today, missing_stop)

    # 6. Checks before giving a dose (severe reaction, acute illness): asked, and
    #    applied, only when a dose would be given.
    if answer.status in NEEDED:
        answer.missing_facts = sorted(set(answer.missing_facts) | set(missing_if_indicated))
        for p in postpone:
            answer.reasons.append(Text(template=p["reason"]))
            answer.citations += citations(hs, p["citations"])
            answer.rule_ids.append(p["id"])
    return answer


def _due_from_age(a: VaccineAnswer, age: int, patient: PatientFacts, facts: dict, rules: dict,
                  today: date) -> None:
    """Not recommended yet only because of the age (rule key `due_from_age`): say from which
    age (and date, with a birth date) it is, and what OKP pays then, with that rule's source.
    Status and next_date stay as they are: nothing is due today."""
    params: dict = {"age": age}
    if patient.birth_date is not None:
        when = add_years(patient.birth_date, age)
        if when > today:
            params["date"] = when.isoformat()
            a.calculation.append(Text(template="calc_due_from_age", params=dict(params)))
    a.reasons.append(Text(template="due_from_age", params=params))
    later = {**facts, "age": age}
    for cov in rules.get("coverage", []):
        ok, _ = check_all(cov["when"], later)
        if not ok:
            continue
        if cov["outcome"] == "covered":
            a.reasons.append(Text(template="coverage_from_age_covered", params={"age": age}))
        elif cov["outcome"] == "not_covered":
            a.reasons.append(Text(template="coverage_from_age_not_covered", params={"age": age}))
        else:
            break
        a.citations += citations(rules, cov["citations"])
        a.rule_ids.append(cov["id"])
        break


def _medical(v: Vaccine, patient: PatientFacts, facts: dict, rules: dict, today: date,
             missing_stop: list[str]) -> VaccineAnswer:
    """Indication, coverage, schedule and injury for one vaccine, once no doctor stop applies."""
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
        if indication.get("due_from_age"):
            _due_from_age(answer, int(indication["due_from_age"]), patient, facts, rules, today)
        return answer

    # 3. Coverage (OKP). A rule may also state 'not_covered' with its source. If no
    #    rule applies (or one can't be decided yet), coverage stays 'unknown': never guessed.
    _set_coverage(answer, "unknown", [])
    for cov in rules.get("coverage", []):
        ok, _ = check_all(cov["when"], facts)
        if ok:
            _set_coverage(answer, cov["outcome"], citations(rules, cov["citations"]))
            answer.citations += citations(rules, cov["citations"])
            answer.rule_ids.append(cov["id"])
            if cov.get("reason"):
                answer.reasons.append(Text(template=cov["reason"]))
            break

    # 4. Schedule
    sched = indication.get("schedule") or rules["schedule"]
    calc: list[Text] = []
    doses = _doses(patient, v, sched, calc)
    kind = sched.get("type", "series")
    if kind == "series" and "codes" in sched:
        _series_by_code(answer, sched, doses, patient, today, rules, calc)
    elif kind == "series":
        _series(answer, sched, doses, today, rules, calc)
    elif kind == "multi":
        _multi(answer, sched, doses, today, rules, calc)
    elif kind == "seasonal":
        _seasonal(answer, sched, doses, today, rules, calc)
    elif kind == "booster":
        _booster(answer, sched, doses, patient, today, rules, calc)
    else:
        raise ValueError(f"{v.value}: unknown schedule type {kind!r}")

    # 5. Tetanus after an injury (dT only): overrides the routine booster when needed.
    if "injury" in rules:
        _injury(answer, rules, doses, patient, facts, today, calc)

    answer.calculation = calc
    return answer


def _series(a: VaccineAnswer, sched: dict, doses: list[HistoryEntry], today: date,
            rules: dict, calc: list[Text]) -> None:
    if any(_unclear(h) for h in doses):
        return _history_unclear(a)
    if sched.get("citation"):
        a.citations += citations(rules, [sched["citation"]])
    given, needed = len(doses), sched["doses"]
    calc.append(Text(template="calc_doses_found", params={"n": given, "needed": needed}))
    if given == 0:
        a.status, a.next_date = "due", today
        calc.append(Text(template="calc_start_now", params={"date": today.isoformat()}))
        return
    last = doses[-1].date
    if given >= needed:
        calc.append(Text(template="calc_series_complete"))
        if sched.get("complete"):
            a.reasons.append(Text(template=sched["complete"]["reason"]))
            a.citations += citations(rules, sched["complete"]["citations"])
        years = sched.get("booster_every_years")
        if not years:
            a.status = "not_due"
            return
        nxt = add_years(last, years)
        calc += [
            Text(template="calc_last_dose", params={"date": last.isoformat(), "dose": given}),
            Text(template="calc_add_years", params={"years": years}),
            Text(template="calc_next_date", params={"date": nxt.isoformat()}),
        ]
        a.next_date = max(nxt, today)
        a.status = "booster_due" if nxt <= today else "not_due"
        if sched.get("booster_citation"):
            a.citations += citations(rules, [sched["booster_citation"]])
        return
    months = sched["intervals_months"][given - 1]
    nxt = add_months(last, months)
    calc += [
        Text(template="calc_last_dose", params={"date": last.isoformat(), "dose": given}),
        Text(template="calc_add_interval", params={"months": months}),
        Text(template="calc_next_date", params={"date": nxt.isoformat()}),
    ]
    a.next_date = max(nxt, today)
    a.status = "catch_up" if nxt <= today else "not_due"


def _series_by_code(a: VaccineAnswer, sched: dict, doses: list[HistoryEntry], patient: PatientFacts,
                    today: date, rules: dict, calc: list[Text]) -> None:
    """Earlier doses of different types (D01 p.16 for pneumococcal). Every dose needs
    a type the source names; otherwise ask, never guess."""
    if any(_unclear(h) for h in doses):
        return _history_unclear(a)
    if sched.get("citation"):
        a.citations += citations(rules, [sched["citation"]])
    calc.append(Text(template="calc_doses_found", params={"n": len(doses), "needed": sched["doses"]}))
    if not doses:
        a.status, a.next_date = "due", today
        calc.append(Text(template="calc_start_now", params={"date": today.isoformat()}))
        return
    codes = sched["codes"]
    complete, top_up = False, []
    for h in doses:
        rule = codes.get(h.vaccine_code or "")
        if rule is None:  # no type read, or a type the source does not name
            a.status, a.next_date = "info_missing", None
            a.reasons.append(Text(template="history_type_unclear", params={"date": h.date.isoformat()}))
            return
        calc.append(Text(template="calc_dose_type", params={"date": h.date.isoformat(), "code": h.vaccine_code}))
        a.citations += citations(rules, [rule["citation"]])
        if "counts_from_age" in rule:
            lo, hi = _ages_at(patient, h.date, today)
            if lo < rule["counts_from_age"] <= hi:
                a.status, a.next_date = "info_missing", None
                a.reasons.append(Text(template="history_age_at_dose_unclear", params={"date": h.date.isoformat()}))
                _add_missing(a, "birth_date")
                return
            if hi < rule["counts_from_age"]:  # the source only covers a dose from this age on
                a.status, a.next_date = "info_missing", None
                a.reasons.append(Text(template="history_dose_before_age",
                                      params={"date": h.date.isoformat(), "age": rule["counts_from_age"]}))
                return
            complete = True
        else:
            top_up.append((h, rule["then_one_more_after_months"]))
    if complete:
        a.status = "not_due"
        calc.append(Text(template="calc_series_complete"))
        return
    h, months = top_up[-1]
    nxt = add_months(h.date, months)
    calc += [Text(template="calc_add_interval", params={"months": months}),
             Text(template="calc_next_date", params={"date": nxt.isoformat()})]
    a.next_date = max(nxt, today)
    a.status = "due" if nxt <= today else "not_due"


# How the series of a 'multi' schedule combine into one status: the most
# actionable wins, and anything unclear makes the whole answer ask.
_COMBINE = ["info_missing", "due", "catch_up", "booster_due", "not_due"]


def _multi(a: VaccineAnswer, sched: dict, doses: list[HistoryEntry], today: date,
           rules: dict, calc: list[Text]) -> None:
    series = sched["series"]
    keys = {id(sub): {_product_key(p) for p in sub["products"]} for sub in series}

    def named(h: HistoryEntry, sub: dict) -> bool:
        # By product name, or by the vaccine code the booklet reader looked up (reader/
        # lookup table, not a model): 'Menevo' misread, but code MenACWY -> ACWY series.
        # A known name as a whole word is enough: 'Menveo ACWY', 'Bexsero (1/2)'.
        found = {_product_key(h.product), _product_key(h.vaccine_code)} - {""}
        return bool(found & keys[id(sub)]) or any(
            re.search(rf"(?<![\w-]){re.escape(k)}(?![\w-])", f) for f in found for k in keys[id(sub)] if k)

    def belongs(h: HistoryEntry, sub: dict) -> bool:
        # Exactly one series: an entry naming products of two series ('Menveo + Bexsero') is unclear.
        return named(h, sub) and sum(named(h, other) for other in series) == 1

    unassigned = [h for h in doses if not any(belongs(h, sub) for sub in series)]
    if unassigned:
        # Which series a dose belongs to depends on the product: ask, never guess.
        for h in unassigned:
            calc.append(Text(template="calc_product_unassigned", params={"product": h.product or h.raw_text}))
        return _history_unclear(a)

    results = []
    for sub in series:
        part = VaccineAnswer(vaccine=a.vaccine, status="not_due")
        sub_calc = [Text(template=sub["header"])]
        mine = [h for h in doses if belongs(h, sub)]
        _series(part, sub, mine, today, rules, sub_calc)
        calc += sub_calc
        a.citations += part.citations
        a.reasons += [r for r in part.reasons if r not in a.reasons]
        results.append(part)

    a.status = min((p.status for p in results), key=_COMBINE.index)
    if a.status == "not_due":
        dates = [p.next_date for p in results if p.next_date is not None]
        a.next_date = min(dates) if dates else None
    elif a.status != "info_missing":
        a.next_date = today


def _seasonal(a: VaccineAnswer, sched: dict, doses: list[HistoryEntry], today: date,
              rules: dict, calc: list[Text]) -> None:
    """One dose per season. The season starts at `window_start` (mid-October, from
    the source). The sources give no other date, so no other date is used."""
    if any(_unclear(h) for h in doses):
        return _history_unclear(a)
    a.citations += citations(rules, sched["citations"])
    m, d = (int(x) for x in sched["window_start"].split("-"))
    start = date(today.year, m, d)
    if start > today:
        start = date(today.year - 1, m, d)
    calc.append(Text(template="calc_season", params={"start": start.isoformat()}))

    this_season = [h for h in doses if h.date >= start]
    if this_season:
        nxt = date(start.year + 1, m, d)
        a.status, a.next_date = "not_due", nxt
        calc += [
            Text(template="calc_season_dose_found", params={"date": this_season[-1].date.isoformat()}),
            Text(template="calc_next_season", params={"date": nxt.isoformat()}),
        ]
        return

    calc.append(Text(template="calc_no_season_dose"))
    # A dose earlier in the same year, before mid-October, may have been meant for
    # this season. The sources don't say, so the answer says it for the pharmacist.
    flag = sched.get("dose_before_window")
    early = [h for h in doses if h.date.year == start.year and h.date < start]
    if flag and early:
        a.reasons.append(Text(template=flag["reason"], params={"date": early[-1].date.isoformat()}))

    earliest = today
    gap = sched.get("min_months_since_last")
    if gap and doses:
        last = doses[-1].date
        after = add_months(last, gap)
        calc += [
            Text(template="calc_last_dose", params={"date": last.isoformat(), "dose": len(doses)}),
            Text(template="calc_add_interval", params={"months": gap}),
            Text(template="calc_next_date", params={"date": after.isoformat()}),
        ]
        earliest = max(earliest, after)
    if earliest <= today:
        a.status, a.next_date = "due", today
        calc.append(Text(template="calc_due_now", params={"date": today.isoformat()}))
    else:
        a.status, a.next_date = "not_due", earliest


def _booster(a: VaccineAnswer, sched: dict, doses: list[HistoryEntry], patient: PatientFacts,
             today: date, rules: dict, calc: list[Text]) -> None:
    # A confirmed entry without a full date (e.g. "1977") still counts towards the
    # basic immunisation; only dated entries are used for the interval.
    if any(_unclear(h, allow_undated=True) for h in doses):
        return _history_unclear(a)
    n, need = len(doses), sched["min_doses"]
    calc.append(Text(template="calc_doses_found", params={"n": n, "needed": need}))
    if n < need:
        cu = sched["catch_up"]
        a.status, a.next_date = "doctor_needed", None
        _set_coverage(a, "medical_order", citations(rules, cu["citations"]))
        a.reasons = [Text(template=cu["reason"])]
        a.citations += citations(rules, cu["citations"])
        a.rule_ids.append(cu["id"])
        return
    dated = [h for h in doses if h.date is not None]
    if not dated:
        return _history_unclear(a)
    a.citations += citations(rules, sched["citations"])
    last = dated[-1].date
    lo, hi = _ages_at(patient, last, today)
    calc += [
        Text(template="calc_last_dose", params={"date": last.isoformat(), "dose": n}),
        Text(template="calc_age_at_dose", params={"age": str(lo) if lo == hi else f"{lo}–{hi}"}),
    ]

    # Fixed dose at an exact age (dTpa at 25), whatever the routine interval says,
    # if the minimum gap to the last tetanus dose is respected.
    fixed = sched.get("fixed_age_dose")
    fixed_too_soon = None
    if fixed and patient.age == fixed["age"]:
        a.citations += citations(rules, fixed["citations"])
        earliest = add_years(last, fixed["min_years_since_last"])
        calc.append(Text(template="calc_fixed_age_dose", params={
            "age": fixed["age"], "years": fixed["min_years_since_last"], "date": earliest.isoformat()}))
        if earliest <= today:
            a.status, a.next_date = "booster_due", today
            a.reasons.append(Text(template=fixed["reason"]))
            calc.append(Text(template="calc_due_now", params={"date": today.isoformat()}))
            return
        fixed_too_soon = Text(template=fixed["too_soon"]["reason"], params={"date": earliest.isoformat()})

    # Each possible age at the last dose gives a due date (or a due age).
    due: list[date | None] = []
    bands = []
    for age in sorted({lo, hi}):
        band = _band(sched["bands"], age)
        if band not in bands:
            bands.append(band)
    for band in bands:
        if "years" in band:
            calc.append(Text(template="calc_add_years", params={"years": band["years"]}))
            due.append(add_years(last, band["years"]))
        else:
            # Last dose in childhood: next booster at a fixed age (25).
            # With a birth date, that birthday is the due date; without one, only "due
            # already" (age reached) is known.
            calc.append(Text(template="calc_booster_at_age", params={"age": band["at_age"]}))
            if patient.birth_date is not None:
                due.append(add_years(patient.birth_date, band["at_age"]))
            else:
                due.append(today if patient.age >= band["at_age"] else None)

    if fixed_too_soon:
        a.reasons.append(fixed_too_soon)
    if all(d is not None and d <= today for d in due):
        first = min(due)
        a.status, a.next_date = "booster_due", today
        calc += [Text(template="calc_next_date", params={"date": first.isoformat()}),
                 Text(template="calc_due_now", params={"date": today.isoformat()})]
    elif all(d is None or d > today for d in due):
        a.status = "not_due"
        known = [d for d in due if d is not None]
        if len(due) == 1 and known:
            a.next_date = known[0]
            calc.append(Text(template="calc_next_date", params={"date": known[0].isoformat()}))
        else:
            # Depends on the exact birth date; not due today either way.
            a.next_date = None
            calc.append(Text(template="calc_next_date_needs_birth_date"))
    else:
        # Due or not depends on the exact birth date: ask, never guess.
        a.status, a.next_date = "info_missing", None
        a.reasons.append(Text(template="dtp_age_at_dose_unclear"))
        _add_missing(a, "birth_date")


def _injury(a: VaccineAnswer, rules: dict, doses: list[HistoryEntry], patient: PatientFacts,
            facts: dict, today: date, calc: list[Text]) -> None:
    inj = rules["injury"]
    injured = check({"fact": "recent_injury", "eq": "yes"}, facts)
    if injured is None:
        _add_missing(a, "recent_injury")
        return
    if not injured or a.status == "info_missing":
        return
    a.rule_ids.append(inj["id"])
    a.citations += citations(rules, inj["citations"])
    if len(doses) < rules["schedule"]["min_doses"]:
        # Post-exposure without complete basic immunisation: medical order (and
        # possibly tetanus immunoglobulin).
        a.status, a.next_date = "doctor_needed", None
        _set_coverage(a, "medical_order", citations(rules, inj["incomplete"]["citations"]))
        a.reasons = [Text(template=inj["incomplete"]["reason"])]
        a.citations += citations(rules, inj["incomplete"]["citations"])
        return
    last = max(h.date for h in doses if h.date is not None)
    band = _band(inj["bands"], patient.age)
    any_wound = add_years(last, band["any_wound_years"])
    clean_wound = add_years(last, band["clean_wound_years"])
    calc += [
        Text(template="calc_injury_any_wound", params={"years": band["any_wound_years"], "date": any_wound.isoformat()}),
        Text(template="calc_injury_clean_wound", params={"years": band["clean_wound_years"], "date": clean_wound.isoformat()}),
    ]
    if today > clean_wound:
        needed = True
    elif today > any_wound:
        clean = check({"fact": "wound_clean_superficial", "eq": "yes"}, facts)
        if clean is None:
            a.status, a.next_date = "info_missing", None
            a.reasons.append(Text(template="dtp_injury_wound_type"))
            _add_missing(a, "wound_clean_superficial")
            return
        needed = not clean
    else:
        needed = False

    if not needed:
        a.reasons.append(Text(template=inj["no_booster"]["reason"]))
        return
    # Booster needed. The sources disagree on whether the pharmacy may give it at OKP
    # cost (D02 p.4 vs D03 p.4): resolved to the safe side, refer to a doctor, and
    # tell the pharmacist that D03 says otherwise.
    ref = inj["refer"]
    a.status, a.next_date = "doctor_needed", today
    _set_coverage(a, "medical_order", citations(rules, ref["citations"]))
    a.reasons += [Text(template=inj["booster"]["reason"]), Text(template=ref["reason"]),
                  Text(template=ref["note"])]
    a.citations += citations(rules, ref["citations"])
