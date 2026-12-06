"""Why was a field sent to review? Counts the reasons over the scored booklets, split into
false alarms (value correct) and catches (value wrong), so a change to a check can be judged
on both sides.

    python tools/review_reasons.py runs/baseline J1 B1 B2 B3 B4 B5
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import evaluate  # noqa: E402


def reasons(e: dict, field: str) -> list[str]:
    """The checks that sent this field to review (generalised, without the values)."""
    c = e["confidence"].get(field) or {}
    out = []
    if c.get("score") is not None and c["score"] < 0.9:
        out.append(f"score<0.90 (model {c.get('p_model')}, check {c.get('p_check')})")
    out += [f"flag:{f}" for f in e.get("flags") or [] if f not in ("no_stamp", "dose_number_noted")]
    for n in c.get("notes") or []:
        n = re.sub(r"'[^']*'|\"[^\"]*\"|\d[\d./]*", "…", n)
        out.append("note:" + n[:70])
    return out


def main(run: str, ids: list[str]) -> None:
    pats, gt_rows = evaluate.load_gt()
    folder = HERE / "data" / "outputs" / run
    fa, caught, missed = Counter(), Counter(), []
    for bid in ids:
        got = json.load(open(folder / f"{bid}.json", encoding="utf-8"))["entries"]
        used = set()
        for er in gt_rows[bid]:
            page = int(er["page"])
            facing = page + 1 if page % 2 else page - 1
            pick = None
            for p in (page, facing):
                cands = [i for i, g in enumerate(got) if g["page"] == p and i not in used]
                if (pick := evaluate.pair(er, cands, got, gt_rows[bid])) is not None:
                    break
            if pick is None:
                continue
            used.add(pick)
            g = got[pick]
            exp_date = er["date_iso"] if er["date_precision"] == "day" else None
            for field, ok in (("date", g["date_iso"] == exp_date or (exp_date is None and g["date_precision"] != "day")),
                              ("vaccine", g["vaccine_code"] == (er["vaccine_code"] or None))):
                review = (g["confidence"].get(field) or {}).get("needs_review")
                if ok and review:
                    fa.update(f"{field} {r}" for r in reasons(g, field))
                elif not ok and review:
                    caught.update(f"{field} {r}" for r in reasons(g, field))
                elif not ok:
                    missed.append(f"{bid} p{er['page']} r{er['row']} {field}: got "
                                  f"{g['date_iso'] if field == 'date' else g['vaccine_code']}, expected "
                                  f"{exp_date if field == 'date' else er['vaccine_code']}")
    print("FALSE ALARMS by reason (correct values sent to review):")
    for r, n in fa.most_common(25):
        print(f"  {n:3}  {r}")
    print("\nCATCHES by reason (wrong values sent to review):")
    for r, n in caught.most_common(25):
        print(f"  {n:3}  {r}")
    print("\nMISSED (wrong, not sent to review):", *missed, sep="\n  ")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
