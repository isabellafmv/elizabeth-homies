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
NEEDS_REVIEW = "needs_review"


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
    if _review(conf, "date", "vaccine"):
        flags.append(NEEDS_REVIEW)
    return HistoryEntry(
        vaccine=vaccine,
        product=e.get("product"),
        date=e.get("date_iso") if e.get("date_precision") == "day" else None,
        dose_no=_dose_no(e.get("dose_note")),
        origin="booklet",
        confidence=min(_score(conf, "date"), _score(conf, "vaccine")),
        confirmed=False,
        raw_text=f"{e.get('date_raw') or '?'} | {e.get('vaccine_raw') or '?'}",
        vaccine_code=e.get("vaccine_code"),
        flags=flags,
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
