"""The patient's take-home timeline: when to come back for which vaccination.

Deterministic, no language model. Built from the engine's answers (evaluate.py)
and the same rule files, never from anything else:

  next_dose      the open dose of a series, from the answer's next_date
  booster        the next booster (dT by the age at the last dose, TBE every 10 years)
  seasonal       the next season window as the source gives it (flu, COVID-19)
  age_milestone  a vaccine the rules recommend from a future age (shingles 65, RSV 75 ...),
                 dated by the birth date, or "from age N" when only the age is known

A vaccine due today (or overdue) is one item with when_precision "now", never a
future date. Skipped, never guessed: answers that still need a fact
(`missing_facts`, `info_missing`), "doctor needed" answers (the UI says "ask your
doctor"), a date that depends on an unknown birth date, and anything beyond
HORIZON_YEARS. A next dose that would follow a dose given today is not projected:
it depends on the day the dose is actually given.
Every item carries the citations of the rule that dates it.
"""
from __future__ import annotations

from datetime import date

from contracts.models import Citation, PatientFacts, PlanItem, Text, VaccineAnswer
from engine.conditions import check_all
from engine.dates import add_years
from engine.evaluate import NEEDED, _hard_stops, postponed
from engine.loader import citations, vaccine_rules

HORIZON_YEARS = 10


def upcoming(answers: list[VaccineAnswer], facts: PatientFacts, today: date) -> list[PlanItem]:
    """Plan items for every answered vaccine, sorted by date ("now" first).
    `facts` must be resolved (engine.facts.resolve: age from the birth date)."""
    horizon = add_years(today, HORIZON_YEARS)
    items: list[PlanItem] = []
    for a in answers:
        rules = vaccine_rules(a.vaccine)
        if rules is None or a.missing_facts or a.status in ("info_missing", "doctor_needed"):
            continue
        indication = next((i for i in rules["indications"] if a.rule_ids and i["id"] == a.rule_ids[0]), None)
        if indication is None:  # a hard stop or another rule answered: nothing to plan
            continue
        sched = indication.get("schedule") or rules["schedule"]
        if indication["outcome"] == "recommended":
            items += _from_answer(a, rules, indication, sched, today)
        else:
            items += _milestone(a, rules, facts, today)
    items = [i for i in items if i.when is None or i.when <= horizon]
    return sorted(items, key=lambda i: _sort_key(i, facts, today))


def _sort_key(i: PlanItem, facts: PatientFacts, today: date) -> tuple:
    if i.when_precision == "now":
        return (0, today, i.vaccine.value)
    when = i.when
    if when is None:  # from_age: order by the years still to go
        when = add_years(today, int(i.reason.params["age"]) - (facts.age or 0))
    return (1, when, i.vaccine.value)


def _sched_citations(rules: dict, sched: dict, *keys: str) -> list[Citation]:
    ids: list[str] = []
    for k in keys:
        v = sched.get(k)
        ids += v if isinstance(v, list) else [v] if v else []
    for sub in sched.get("series", []):  # multi: each series names its own source
        if sub.get("citation"):
            ids.append(sub["citation"])
    return citations(rules, list(dict.fromkeys(ids)))


def _dose_after(a: VaccineAnswer) -> int | None:
    """Number of the next dose, from the engine's calc_last_dose step."""
    last = [c for c in a.calculation if c.template == "calc_last_dose"]
    return int(last[-1].params["dose"]) + 1 if last else None


def _note(rules: dict, sched: dict) -> tuple[Text | None, list[Citation]]:
    """The source's best time in the year (RSV), shown next to the item."""
    w = sched.get("ideal_window")
    if not w:
        return None, []
    return (Text(template=w["note"], params={"start": w["start"], "end": w["end"]}),
            citations(rules, [w["citation"]]))


def _item(a: VaccineAnswer, kind: str, when: date | None, precision: str, template: str,
          cites: list[Citation], params: dict | None = None, window_end: date | None = None,
          note: Text | None = None) -> PlanItem:
    return PlanItem(vaccine=a.vaccine, kind=kind, when=when, when_precision=precision,
                    window_end=window_end, note=note, citations=cites,
                    reason=Text(template=template, params={"vaccine": a.vaccine.value, **(params or {})}))


def _now_template(a: VaccineAnswer) -> str:
    return "pt_plan_postponed" if postponed(a) else "pt_plan_now"


def _from_answer(a: VaccineAnswer, rules: dict, indication: dict, sched: dict, today: date) -> list[PlanItem]:
    kind_of = sched.get("type", "series")
    if kind_of == "seasonal":
        return _seasonal(a, rules, sched, today)
    note, note_cites = _note(rules, sched)
    if kind_of == "booster":
        kind = "booster"
        cites = _sched_citations(rules, sched, "citations") + citations(rules, indication["citations"])
    else:
        n_series = len(sched.get("series", [])) or 1
        complete = [c.template for c in a.calculation].count("calc_series_complete") >= n_series
        kind = "booster" if complete else "next_dose"
        cites = _sched_citations(rules, sched, "booster_citation" if complete else "citation")
    cites = _unique(cites + note_cites)

    if a.status in NEEDED:
        return [_item(a, kind, today, "now", _now_template(a), cites, note=note)]
    if a.next_date is None or a.next_date <= today:
        return []  # not due, and no date the rules can give (e.g. needs the exact birth date)
    params: dict = {}
    if kind == "next_dose" and (dose := _dose_after(a)):
        params["dose"] = dose
    if kind == "booster" and sched.get("booster_every_years"):
        params["years"] = sched["booster_every_years"]
    return [_item(a, kind, a.next_date, "date", f"pt_plan_{kind}", cites, params, note=note)]


def _seasonal(a: VaccineAnswer, rules: dict, sched: dict, today: date) -> list[PlanItem]:
    """Due now: 'now' plus next season's window. Done this season: next season's
    window. Not yet (minimum gap, COVID-19): from the day the gap ends."""
    cites = _sched_citations(rules, sched, "citations")
    m, d = (int(x) for x in sched["window_start"].split("-"))
    start = date(today.year, m, d)
    if start > today:
        start = date(today.year - 1, m, d)

    def window(year: int) -> PlanItem:
        end = None
        if sched.get("window_end"):
            em, ed = (int(x) for x in sched["window_end"].split("-"))
            end = date(year, em, ed)
        return _item(a, "seasonal", date(year, m, d), "season", "pt_plan_seasonal", cites, window_end=end)

    if a.status in NEEDED:
        return [_item(a, "seasonal", today, "now", _now_template(a), cites), window(start.year + 1)]
    if a.next_date is None:
        return []
    if a.next_date == date(start.year + 1, m, d):
        return [window(start.year + 1)]
    return [_item(a, "seasonal", a.next_date, "from_date", "pt_plan_seasonal_from", cites)]


def _milestone(a: VaccineAnswer, rules: dict, facts: PatientFacts, today: date) -> list[PlanItem]:
    """Not recommended today: the first future age (within the horizon) at which the
    same rules recommend it, every other fact unchanged. A doctor stop or an unknown
    fact on the way ends the search: nothing is guessed."""
    if facts.age is None:
        return []
    base = facts.model_dump()
    for age in range(facts.age + 1, facts.age + HORIZON_YEARS + 1):
        f = {**base, "age": age}
        stop, _postpone, ask, _ = _hard_stops(f)
        if stop or ask:
            return []
        rule = None
        for r in rules["indications"]:
            ok, _unknown = check_all(r["when"], f)
            if ok is None:
                return []
            if ok:
                rule = r
                break
        if rule is None or rule["outcome"] != "recommended":
            continue
        sched = rule.get("schedule") or rules["schedule"]
        note, note_cites = _note(rules, sched)
        cites = _unique(citations(rules, rule["citations"]) + note_cites)
        if facts.birth_date is not None:
            return [_item(a, "age_milestone", add_years(facts.birth_date, age), "from_date",
                          "pt_plan_age_milestone", cites, {"age": age}, note=note)]
        return [_item(a, "age_milestone", None, "from_age", "pt_plan_age_milestone", cites,
                      {"age": age}, note=note)]
    return []


def _unique(cites: list[Citation]) -> list[Citation]:
    seen, out = set(), []
    for c in cites:
        k = (c.doc_id, c.page, c.quote)
        if k not in seen:
            seen.add(k)
            out.append(c)
    return out
