"""Compare data/outputs/<id>.json with ground_truth/ and check the uncertainty is useful.

    python evaluate.py B1 B2 B3 B4 B5

Per field (vaccine code, date, patient fields):
  accuracy      value equals the reference
  caught        of the WRONG values, how many had needs_review=True  (want ~100%)
  false alarms  of the CORRECT values, how many were sent to review   (want low: 30 s target)
Rows are matched by page and date first, then by order on the page.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

GT = Path("ground_truth")


def load_gt():
    pats = {r["booklet_id"]: r for r in csv.DictReader(open(GT / "patients.csv", encoding="utf-8"))}
    rows = defaultdict(list)
    for r in csv.DictReader(open(GT / "entries.csv", encoding="utf-8")):
        rows[r["booklet_id"]].append(r)
    return pats, rows


def main(ids, folder: str = "data/outputs"):
    pats, gt_rows = load_gt()
    stats = defaultdict(lambda: defaultdict(int))   # field -> counters
    problems = []

    def score(field, ok, review, where, got, exp):
        s = stats[field]
        s["n"] += 1
        s["ok"] += ok
        if not ok:
            s["wrong"] += 1
            s["caught"] += review
            problems.append(f"{'caught ' if review else 'MISSED '} {where} {field}: got {got!r}, expected {exp!r}")
        else:
            s["false_alarm"] += review

    for bid in ids:
        out = json.load(open(f"{folder}/{bid}.json", encoding="utf-8"))
        p, gp = out["patient"], pats[bid]
        pc = p["confidence"]
        for field, got, exp, ck in [
            ("dob", p["date_of_birth"], gp["date_of_birth"], "date_of_birth"),
            ("sex", p["sex"], gp["sex"], "sex"),
            ("last_name", p["last_name"], gp["last_name"], "last_name"),
            ("canton", p["canton"], gp["canton"], "postcode_city"),
        ]:
            score(field, (got or "") == exp, pc.get(ck, {}).get("needs_review", False), bid, got, exp)

        exp_rows = gt_rows[bid]
        got_rows = out["entries"]
        stats["rows"]["expected"] += len(exp_rows)
        stats["rows"]["extracted"] += len(got_rows)
        used = set()
        for er in exp_rows:
            page = int(er["page"])
            facing = page + 1 if page % 2 else page - 1      # other page of the same photo
            pick = None
            for p in (page, facing):
                cands = [i for i, g in enumerate(got_rows) if g["page"] == p and i not in used]
                if (pick := pair(er, cands, got_rows, exp_rows)) is not None:
                    break
            where = f"{bid} p{er['page']} r{er['row']} ({er['date_raw']} {er['vaccine_raw']})"
            if pick is None:
                stats["rows"]["missing"] += 1
                problems.append(f"MISSING {where}")
                continue
            used.add(pick)
            g = got_rows[pick]
            c = g["confidence"]
            # Expected date: the reference only claims what is legible (precision).
            exp_date = er["date_iso"] if er["date_precision"] == "day" else None
            got_date = g_date(g) if g["date_precision"] == "day" else None
            score("date", got_date == exp_date, c["date"]["needs_review"], where, g["date_raw"], er["date_raw"])
            exp_code = er["vaccine_code"] or None
            score("vaccine", g["vaccine_code"] == exp_code, c["vaccine"]["needs_review"], where,
                  f"{g['vaccine_raw']} -> {g['vaccine_code']}", exp_code)
        stats["rows"]["extra"] += len(got_rows) - len(used)

    print("\n".join(problems))
    print()
    r = stats.pop("rows")
    print(f"rows: {r['expected']} expected, {r['extracted']} extracted, {r['missing']} missing, {r['extra']} extra")
    print(f"{'field':<10} {'accuracy':>9} {'caught':>14} {'false alarms':>14}")
    for f, s in stats.items():
        caught = f"{s['caught']}/{s['wrong']}" if s["wrong"] else "-"
        fa = f"{s['false_alarm']}/{s['ok']}"
        print(f"{f:<10} {s['ok']:>4}/{s['n']:<4} {caught:>14} {fa:>14}")


def pair(er, cands, got_rows, exp_rows):
    """Pair by date, then by date as written, then by vaccine; position only as a last
    resort, so one skipped row doesn't shift every row after it."""
    pick = next((i for i in cands if g_date(got_rows[i]) == er["date_iso"]), None)
    if pick is None:
        pick = next((i for i in cands if got_rows[i]["date_raw"] == er["date_raw"]), None)
    if pick is None and er["vaccine_code"]:
        pick = next((i for i in cands if got_rows[i]["vaccine_code"] == er["vaccine_code"]
                     and not any(got_rows[i]["date_iso"] == x["date_iso"] for x in exp_rows)), None)
    if pick is None:
        pick = next((i for i in cands if got_rows[i]["row"] == int(er["row"])
                     and not any(got_rows[i]["date_iso"] == x["date_iso"] for x in exp_rows)), None)
    return pick


def g_date(g):
    return g["date_iso"]


if __name__ == "__main__":
    args = sys.argv[1:]
    folder = "data/outputs"
    if args[:1] == ["--run"]:   # score an earlier run: data/outputs/runs/<tag>
        folder, args = f"data/outputs/runs/{args[1]}", args[2:]
    main(args or ["B1", "B2", "B3", "B4", "B5"], folder)
