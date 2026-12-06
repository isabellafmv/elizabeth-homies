"""Date rules: every possible reading of a written date, checked against the birth date
and the vaccine. Rule-based only; when more than one reading survives, all are reported
and the row goes to review. Nothing is filled in or chosen silently.

  "5.11.93"   -> 05.11.1993 (two-digit year: the century that fits after birth and before today)
  "1977"      -> year 1977, or 01.09.1977 if the dots were left out ("1.9.77")
  "?.06.2013" -> June 2013 (month precision; the unreadable day is never guessed)
  "5.5.21" + COVID-19 -> 2021, not 1921: the vaccine did not exist yet
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from schema import REFERENCE_DATE, DatePrecision

PLAUS = {r["code"]: r for r in csv.DictReader(open(Path(__file__).parent / "lookup/plausibility.csv", encoding="utf-8"))}


@dataclass(frozen=True)
class Reading:
    date: date
    precision: DatePrecision
    how: str          # "as written", "two-digit year", "no dots written", "year only"

    def label(self) -> str:
        if self.precision == DatePrecision.year:
            return f"{self.date.year} (year only)"
        if self.precision == DatePrecision.month:
            return f"{self.date:%m.%Y} (month only)"
        return f"{self.date:%d.%m.%Y}" + ("" if self.how == "as written" else f" ({self.how})")


def _span(r: Reading) -> tuple[date, date]:
    """Earliest and latest real date a reading can mean."""
    if r.precision == DatePrecision.year:
        return date(r.date.year, 1, 1), date(r.date.year, 12, 31)
    if r.precision == DatePrecision.month:
        nxt = date(r.date.year + (r.date.month == 12), r.date.month % 12 + 1, 1)
        return r.date, date.fromordinal(nxt.toordinal() - 1)
    return r.date, r.date


def _make(d, m, y, how, dob) -> list[Reading]:
    """d/m may contain '?' (-> lower precision). y is 2 or 4 digits."""
    prec = DatePrecision.day
    if d is None or "?" in d:
        prec, d = DatePrecision.month, "1"
    if m is None or "?" in m:
        prec, m = DatePrecision.year, "1"
    years = [int(y)] if len(y) == 4 else [1900 + int(y), 2000 + int(y)]
    out = []
    for yy in years:
        try:
            dt = date(yy, int(m), int(d))
        except ValueError:
            continue
        r = Reading(dt, prec, how if len(y) == 4 else ("two-digit year" if how == "as written" else how))
        lo, hi = _span(r)
        if lo <= REFERENCE_DATE and (dob is None or hi >= dob):
            out.append(r)
    return out


# Month names and abbreviations (EN / DE / FR / IT), lower case, without dots or accents.
MONTHS = {}
for _n, _names in enumerate([
        "jan januar january janvier janv gen gennaio jaenner jänner", "feb febr februar february fevrier fevr fev febbraio",
        "mar maer maerz marz march mars marzo", "apr april avril avr aprile", "mai may maggio mag",
        "jun juni june juin giu giugno", "jul juli july juillet juil lug luglio", "aug august aout ago agosto",
        "sep sept september septembre set settembre", "okt oct oktober october octobre ott ottobre",
        "nov november novembre", "dez dec dezember december decembre dic dicembre"], start=1):
    for _w in _names.split():
        MONTHS[_w] = _n


def _month(word: str) -> int | None:
    w = word.lower().replace("ä", "ae").translate(str.maketrans("éèêûôîàç", "eeeuoiac")).rstrip(".")
    return MONTHS.get(w) or MONTHS.get(w.replace("ae", "a"))


def readings(raw: str | None, dob: date | None) -> tuple[list[Reading], list[str]]:
    """All readings of a written date that fall between birth and today."""
    if not raw or not raw.strip():
        return [], ["no date"]
    t = re.sub(r"\s+", "", raw.strip())
    t = re.sub(r"([./\-])[./\-]+", r"\1", t)   # a doubled separator is one: "16.4..61" -> "16.4.61"
    sep = r"[./\-]"
    if m := re.fullmatch(rf"([0-9?]{{1,2}}){sep}([0-9?]{{1,2}}){sep}([0-9?]{{2}}|[0-9?]{{4}})", t):
        d, mo, y = m.groups()
        if "?" in y:
            return [], ["year unreadable"]
        return _make(d, mo, y, "as written", dob), []
    if m := re.fullmatch(rf"([0-9?]{{1,2}}){sep}([0-9?]{{4}})", t):
        mo, y = m.groups()
        if "?" in y:
            return [], ["year unreadable"]
        return _make(None, mo, y, "as written", dob), []
    if m := re.fullmatch(r"(\d{4})[./\-](\d{1,2})[./\-](\d{1,2})", t):
        # ISO order, year first: "2019-05-20"
        y, mo, d = m.groups()
        return _make(d, mo, y, "as written", dob), []
    if m := re.fullmatch(r"(?:([0-9?]{1,2})\.?(?:er|st|nd|rd|th)?\.?)?([^\W\d_]{3,10})\.?,?([0-9?]{2}|[0-9?]{4})", t):
        # Written month: "23 Sep 2019", "10. Okt. 2019", "1er janvier 2020", "Okt. 2019"
        d, word, y = m.groups()
        mo = _month(word)
        if mo is None:
            return [], [f"month not recognised: {word!r}"]
        if "?" in y:
            return [], ["year unreadable"]
        return _make(d, str(mo), y, "as written", dob), []
    if re.fullmatch(r"\d{3,8}", t):
        # Digits only: a year, or a date whose dots were left out / not seen.
        out: list[Reading] = []
        if len(t) == 4:
            out += _make(None, None, t, "year only", dob)
        splits = {4: [(1, 1, 2)], 5: [(2, 1, 2), (1, 2, 2)], 6: [(2, 2, 2), (1, 1, 4)],
                  7: [(2, 1, 4), (1, 2, 4)], 8: [(2, 2, 4)]}.get(len(t), [])
        for a, b, c in splits:
            out += _make(t[:a], t[a:a + b], t[a + b:], "no dots written", dob)
        return out, ([] if out else [f"no valid reading of {raw!r}"])
    return [], [f"date format not recognised: {raw!r}"]


def problems(r: Reading, code: str | None, dob: date | None) -> list[str]:
    """Why a reading is implausible for this vaccine and this person (empty = plausible)."""
    p = PLAUS.get(code or "")
    if not p:
        return []
    lo, hi = _span(r)
    out = []
    if p["available_from"] and hi < date.fromisoformat(p["available_from"]):
        out.append(f"{code} did not exist before {p['available_from'][:7]}")
    if dob:
        if p["min_age_days"] and (hi - dob).days < int(p["min_age_days"]):
            out.append(f"age {(hi - dob).days // 365}y at dose is below the usual minimum for {code}")
        if p["max_age_years"] and (lo - dob).days / 365.25 > float(p["max_age_years"]):
            out.append(f"age {int((lo - dob).days / 365.25)}y at dose is above the usual maximum for {code}")
    return out


def resolve(raw: str | None, dob: date | None, code: str | None = None, expiry: str | None = None):
    """-> (date | None, precision, p_check, notes, other_readings[])."""
    cands, notes = readings(raw, dob)
    if not cands:
        why = notes or ["impossible date (before birth, after today or invalid)"]
        return None, DatePrecision.unreadable, 0.0, why, []
    p = 1.0
    checked = [(r, problems(r, code, dob)) for r in cands]
    ok = [r for r, probs in checked if not probs]
    if ok:
        dropped = [f"not {r.label()}: {'; '.join(pr)}" for r, pr in checked if pr]
        notes += dropped
        cands = ok
    else:
        notes += [f"{r.label()}: {'; '.join(pr)}" for r, pr in checked]
        notes.append("no reading is plausible for this vaccine and birth date: check vaccine and date")
        p *= 0.3

    if len(cands) == 1:
        chosen = cands[0]
    elif len({r.date.year for r in cands}) == 1 and any(r.precision == DatePrecision.year for r in cands):
        # e.g. "1977": the year is certain, the exact day only if the dots were left out.
        chosen = next(r for r in cands if r.precision == DatePrecision.year)
    else:
        chosen = max(cands, key=lambda r: r.date)
        notes.append("more than one reading fits: " + ", ".join(r.label() for r in cands))
        p *= 0.5
    others = [r.label() for r in cands if r != chosen]
    if others and len(cands) > 1 and "more than one" not in " ".join(notes):
        notes.append("could also be " + " or ".join(others))
    if chosen.how == "no dots written":
        notes.append(f"read {raw!r} as {chosen.label()}")
        p *= 0.7
    if chosen.precision != DatePrecision.day:
        notes.append(f"only {chosen.precision.value} known")
        p *= 0.8
    if expiry and chosen.precision == DatePrecision.day and \
            (em := re.fullmatch(r"\s*(\d{1,2})[./-](\d{4})\s*", expiry)):
        if chosen.date > date(int(em.group(2)), int(em.group(1)), 28):
            notes.append(f"date after sticker expiry {expiry}: date or expiry misread?")
            p *= 0.5
    return chosen.date, chosen.precision, round(p, 3), notes, others


if __name__ == "__main__":
    born = date(1959, 8, 2)
    for raw, code in [("1977", "T"), ("14.5.84", "dT"), ("1.7.77", "T"), ("5.5.21", "COVID-19"),
                      ("?.06.2013", "Cholera-oral"), ("010777", "T"), ("12.4.99", "TBE")]:
        print(f"{raw:>10} {code:<14}", resolve(raw, born, code))
    print("B5 hexa on birth date:", resolve("30.09.2007", date(2007, 9, 30), "DTPa-IPV-Hib-HBV"))
    print("1920-born COVID 5.5.21:", resolve("5.5.21", date(1920, 3, 1), "COVID-19"))
