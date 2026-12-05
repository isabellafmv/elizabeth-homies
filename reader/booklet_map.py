"""WP3: the local reader's output (Dominik/booklet_reader, schema.Booklet) -> team contract.

Pure and deterministic: no model, no I/O beyond the lookup CSV. Works on the plain
dict of a Booklet (`Booklet.model_dump(mode="json")`), so it runs without the
reader's image stack and can be tested on the recorded samples. The mapping is
specified in Dominik/booklet_reader/output.md, section 3.
"""
from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

from contracts.models import BookletPerson, BookletRead, HistoryEntry, Vaccine

READER_DIR = Path(__file__).resolve().parents[1] / "Dominik" / "booklet_reader"

# Reader flags that block a row until the pharmacist confirms it (output.md, "flags").
# Our name differs for one: section_mismatch is the contract's "wrong_page".
BLOCKING = {
    "illegible": "illegible",
    "possibly_skipped": "possibly_skipped",
    "implausible_date": "implausible_date",
    "unknown_product": "unknown_product",
    "section_mismatch": "wrong_page",
    "patient_reported": "patient_reported",
    "copied_entry": "copied_entry",
    "year_only": "year_only",
}
# Info only ("no_stamp", "dose_number_noted"): not passed on, because the engine
# (engine/facts.py: usable) and the confirm screen treat every flag as blocking.
NEEDS_REVIEW = "needs_review"  # the person: birth date or sex doubted
# A booklet row names the field the reader doubts, so the pharmacist knows what to check.
REVIEW_FIELD = {"date": "review_date", "vaccine": "review_vaccine"}


@lru_cache
def _case_vaccines() -> dict[str, str]:
    """vaccine_code -> case_vaccine column of lookup/vaccine_codes.csv."""
    with (READER_DIR / "lookup" / "vaccine_codes.csv").open(encoding="utf-8") as f:
        return {r["code"]: r["case_vaccine"] for r in csv.DictReader(f)}


class _Other(Exception):
    """A known vaccine outside the eight (MMR, hepatitis, HPV, ...)."""


def _vaccine(code: str | None) -> Vaccine | None:
    if code is None:
        return None  # not identified: kept, it might be one of the eight
    case = _case_vaccines().get(code)
    if case is None:
        return None  # code not in the table: treat as not identified
    if case == "other":
        raise _Other(code)
    return Vaccine("dtp" if case == "dtp_booster" else case)


def _score(conf: dict, field: str) -> float:
    s = (conf.get(field) or {}).get("score")
    return float(s) if s is not None else 0.0


def _review(conf: dict, *fields: str) -> bool:
    return any((conf.get(f) or {}).get("needs_review") for f in fields)


def _dose_no(note: str | None) -> int | None:
    m = re.search(r"\d+", note or "")
    return int(m.group()) if m else None


def _strike(text: str) -> str:
    """Struck through as in the booklet (U+0336 after each character), no words in any language."""
    return "".join(c + "̶" for c in text)


def _raw_text(e: dict) -> str:
    """'<date> | <vaccine>' as the reader saw it. In a corrected Date cell (reader flag
    "corrected": date_raw is the whole cell, crossed_out the old date) the old date is shown
    struck through, so the pharmacist sees both: "0̶6̶.̶0̶5̶.̶ ̶2̶0̶2̶3̶ 08.05. 2023 | Hepatitis A"."""
    date_raw, vac = e.get("date_raw") or "?", e.get("vaccine_raw") or "?"
    crossed = e.get("crossed_out")
    if crossed:
        date_raw = date_raw.replace(crossed, _strike(crossed), 1) if crossed in date_raw \
            else f"{_strike(crossed)} {date_raw}"
    return f"{date_raw} | {vac}"


# Printed page headings the reader reports (Dominik/booklet_reader/schema.py: Section).
SECTIONS = ("dtp_polio", "mmr", "tbe", "influenza", "other")


def _int(v: object) -> int | None:
    """A position number as the reader gave it; anything else (missing, text) is unknown."""
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def entry(e: dict) -> HistoryEntry | None:
    """One reader row -> HistoryEntry; None for a vaccine outside the eight."""
    try:
        vaccine = _vaccine(e.get("vaccine_code"))
    except _Other:
        return None
    conf = e.get("confidence") or {}
    flags = []
    for f in e.get("flags") or []:
        if f in BLOCKING and BLOCKING[f] not in flags:
            flags.append(BLOCKING[f])
    flags += [flag for field, flag in REVIEW_FIELD.items() if _review(conf, field)]
    return HistoryEntry(
        vaccine=vaccine,
        product=e.get("product"),
        date=e.get("date_iso") if e.get("date_precision") == "day" else None,
        dose_no=_dose_no(e.get("dose_note")),
        origin="booklet",
        confidence=min(_score(conf, "date"), _score(conf, "vaccine")),
        confirmed=False,
        raw_text=_raw_text(e),
        vaccine_code=e.get("vaccine_code"),
        flags=flags,
        photo=_int(e.get("photo")),
        page=_int(e.get("page")),
        row=_int(e.get("row")),
        section=e.get("section") if e.get("section") in SECTIONS else None,
    )


def to_history(booklet: dict) -> list[HistoryEntry]:
    return [h for e in booklet.get("entries") or [] if (h := entry(e)) is not None]


def to_person(patient: dict | None) -> BookletPerson | None:
    """Birth date and sex only (data minimisation). Never name, address, allergies, canton."""
    if not patient:
        return None
    birth, sex = patient.get("date_of_birth"), patient.get("sex")
    sex = sex if sex in ("f", "m") else None
    if birth is None and sex is None:
        return None
    conf = patient.get("confidence") or {}
    return BookletPerson(
        birth_date=birth,
        sex=sex,
        confidence=min(_score(conf, "date_of_birth"), _score(conf, "sex")),
        raw_text=patient.get("date_of_birth_raw"),
        flags=[NEEDS_REVIEW] if _review(conf, "date_of_birth", "sex") else [],
    )


def to_read(booklet: dict) -> BookletRead:
    return BookletRead(person=to_person(booklet.get("patient")), entries=to_history(booklet))
