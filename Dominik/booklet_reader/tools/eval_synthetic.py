"""Score data/outputs/S01..S20.json against the synthetic set's own labels (booklet_XX.json).

    python tools/eval_synthetic.py [--labels DIR]

The labels have no page/row, so rows are paired per booklet: same date and same vaccine
first, then same date, then same vaccine. The expected vaccine code is what our lookup
gives for the labelled brand (all 25 brands in the set map exactly or fuzzily).
Per field: accuracy, wrong values caught by needs_review, correct values sent to review.
Split by the label's legibility (clear / hard).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lookup.lookup import match  # noqa: E402

DEFAULT = ROOT / "../../GSK Data/04_additional_booklets/synthetic_vaccination_booklets_20"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default=str(DEFAULT))
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--last", type=int, default=20)
    a = ap.parse_args()
    labels = Path(a.labels)
    st = defaultdict(lambda: defaultdict(int))
    lines, per_booklet = [], []
    for i in range(a.first, a.last + 1):
        lab = json.loads((labels / f"booklet_{i:02d}.json").read_text(encoding="utf-8"))
        out_path = ROOT / f"data/outputs/S{i:02d}.json"
        if not out_path.exists():
            lines.append(f"S{i:02d}: no output")
            continue
        out = json.loads(out_path.read_text(encoding="utf-8"))
        got = list(out["entries"])
        dob = out["patient"].get("date_of_birth")
        st["dob"]["n"] += 1
        st["dob"]["ok"] += dob == lab["date_of_birth"]
        if dob != lab["date_of_birth"]:
            lines.append(f"S{i:02d} dob: got {dob}, expected {lab['date_of_birth']}")
        exp = [dict(e, code=match(e["brand"]).code or match(e["vaccine"]).code) for e in lab["entries"]]
        day = lambda g: g["date_iso"] if g["date_precision"] == "day" else None  # noqa: E731
        pairs, left = [], list(range(len(got)))
        for rule in ("both", "date", "code"):
            for e in exp:
                if e.get("_p"):
                    continue
                for j in left:
                    g = got[j]
                    if rule == "both" and day(g) == e["date"] and g["vaccine_code"] == e["code"] or \
                       rule == "date" and day(g) == e["date"] or \
                       rule == "code" and g["vaccine_code"] == e["code"] and Flag_ok(g):
                        e["_p"] = True
                        pairs.append((e, g))
                        left.remove(j)
                        break
        b_ok = 0
        for e in exp:
            leg = e["legibility"]
            st["rows_" + leg]["expected"] += 1
            if not e.get("_p"):
                st["rows_" + leg]["missing"] += 1
                lines.append(f"MISSING  S{i:02d} {e['date']} {e['brand']} ({leg})")
        for e, g in pairs:
            leg = e["legibility"]
            for field, ok, rev, gv, ev in [
                ("date", day(g) == e["date"], g["confidence"]["date"]["needs_review"], g["date_raw"], e["date"]),
                ("vaccine", g["vaccine_code"] == e["code"], g["confidence"]["vaccine"]["needs_review"],
                 f"{g['vaccine_raw']} -> {g['vaccine_code']}", e["code"]),
            ]:
                for key in (field, f"{field}_{leg}"):
                    s = st[key]
                    s["n"] += 1
                    s["ok"] += ok
                    s["wrong"] += not ok
                    s["caught"] += (not ok) and rev
                    s["false_alarm"] += ok and rev
                if not ok:
                    lines.append(f"{'caught ' if rev else 'MISSED '} S{i:02d} {field}: got {gv!r}, expected {ev!r} ({leg})")
            b_ok += day(g) == e["date"] and g["vaccine_code"] == e["code"]
        extra = len(left)
        st["rows"]["extra"] += extra
        per_booklet.append(f"S{i:02d}: {len(exp):>2} labelled, {len(got):>2} read, {b_ok:>2} fully right, "
                           f"{extra} extra, {sum(any(c['needs_review'] for c in g['confidence'].values()) for g in got)} to review")
    print("\n".join(lines), "\n")
    print("\n".join(per_booklet), "\n")
    for leg in ("clear", "hard"):
        r = st["rows_" + leg]
        print(f"rows ({leg}): {r['expected']} labelled, {r['missing']} not found")
    print(f"extra rows (read but not in the labels): {st['rows']['extra']}")
    print(f"date of birth: {st['dob']['ok']}/{st['dob']['n']}")
    print(f"{'field':<14} {'accuracy':>10} {'caught':>10} {'false alarms':>14}")
    for f in ("date", "date_clear", "date_hard", "vaccine", "vaccine_clear", "vaccine_hard"):
        s = st[f]
        if s["n"]:
            print(f"{f:<14} {s['ok']:>5}/{s['n']:<4} {(str(s['caught']) + '/' + str(s['wrong'])) if s['wrong'] else '-':>10} "
                  f"{s['false_alarm']:>8}/{s['ok']}")


def Flag_ok(g) -> bool:
    return "possibly_skipped" not in g.get("flags", [])


if __name__ == "__main__":
    main()
