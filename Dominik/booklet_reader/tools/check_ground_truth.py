"""Validate ground_truth/*.csv against schema.py and print a per-patient summary.

Catches transcription mistakes: dates before birth or after "today", vaccination
after the sticker's expiry date, unknown vaccine codes or flags.
"""
from __future__ import annotations

import csv
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from schema import REFERENCE_DATE, VACCINE_CODES, Booklet, Entry, Patient  # noqa: E402

GT = Path(__file__).resolve().parents[1] / "ground_truth"


def nz(v):
    return v if v not in ("", None) else None


def main() -> int:
    patients = {r["booklet_id"]: r for r in csv.DictReader(open(GT / "patients.csv", encoding="utf-8"))}
    entries: dict[str, list[dict]] = {}
    for r in csv.DictReader(open(GT / "entries.csv", encoding="utf-8")):
        entries.setdefault(r["booklet_id"], []).append(r)

    problems = 0
    for bid, p in patients.items():
        patient = Patient(**{k: nz(v) for k, v in p.items() if k in Patient.model_fields})
        es = []
        for r in entries.get(bid, []):
            d = {k: nz(v) for k, v in r.items() if k in Entry.model_fields}
            d["flags"] = [f for f in (r["flags"] or "").split(";") if f]
            e = Entry(**d)
            es.append(e)
            where = f"{bid} p{e.page} r{e.row} ({e.date_raw} {e.vaccine_raw})"
            if e.vaccine_code and e.vaccine_code not in VACCINE_CODES:
                print(f"  ! {where}: unknown vaccine_code {e.vaccine_code}"); problems += 1
            if e.date_iso and patient.date_of_birth and e.date_iso < patient.date_of_birth:
                print(f"  ! {where}: before date of birth"); problems += 1
            if e.date_iso and e.date_iso > REFERENCE_DATE:
                print(f"  ! {where}: after reference date"); problems += 1
            if e.expiry_raw and e.date_iso:
                m, y = (int(x) for x in e.expiry_raw.split("."))
                if e.date_iso > date(y, m, 28):
                    print(f"  ! {where}: given after sticker expiry {e.expiry_raw}"); problems += 1
        b = Booklet(booklet_id=bid, language=p["language"], patient=patient, entries=es)
        pt = b.patient
        flagged = sum(1 for e in b.entries if e.flags)
        print(f"{bid} {pt.first_name} {pt.last_name}, {pt.sex.value}, born {pt.date_of_birth} "
              f"-> age {pt.age_years} on {REFERENCE_DATE}, {pt.canton}, lang={b.language}: "
              f"{len(b.entries)} entries, {flagged} flagged")
    print("OK" if not problems else f"{problems} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
