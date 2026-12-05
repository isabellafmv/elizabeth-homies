"""Convert 02_Cantonal_table.xlsx to JSON keyed by 'CANTON|Vaccine'.

Usage: python scripts/build_cantons.py <path-to-GSK_Data_Pack> [OUT_DIR]
Writes OUT_DIR/cantons.json (default data/generated; gitignored: derived from the data pack).
scripts/update_data.py calls build() with a new table and data/staging.
"""
import json
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.config import GENERATED  # noqa: E402

OUT = GENERATED / "cantons.json"

PERMISSION = {
    "Allowed": "allowed",
    "Not in cantonal list": "not_in_list",
    "Follow-up doses only": "follow_up_only",
}


def sheet_dicts(ws):
    rows = list(ws.iter_rows(values_only=True))
    return [dict(zip(rows[0], r)) for r in rows[1:] if any(r)]


def main(pack: Path, out_dir: Path = GENERATED) -> dict:
    return build(pack / "02_Cantonal_table.xlsx", out_dir)


def build(xlsx: Path, out_dir: Path, log=print) -> dict:
    """Write out_dir/cantons.json from the cantonal table and return it."""
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    cantons = {c["Canton"]: c for c in sheet_dicts(wb["Cantons"])}
    rules = {}
    for r in sheet_dicts(wb["Rules"]):
        raw = r["Pharmacist may vaccinate"]
        if raw not in PERMISSION:
            raise ValueError(f"Unknown permission value {raw!r} in {r['Key']}")
        c = cantons[r["Canton"]]
        rules[r["Key"]] = {
            "canton": r["Canton"],
            "canton_name": r["Canton name"],
            "vaccine": r["Vaccine"],
            "permission": PERMISSION[raw],
            "permission_raw": raw,  # verbatim cell, quoted in citations
            "min_age": int(r["Min. age"]) if r["Min. age"] else None,
            "prescription": r["Prescription needed"],
            "note": r["Vaccine-specific note"],
            "pharmasuisse": r["pharmaSuisse 11.11.2026"],
            "status": r["Status"],
            "source": r["Source"],
            "source_url": r["Source URL"],
            "source_date": r["Source date"],
            "general_conditions": c["General conditions"],
            "second_check": c["Second check"],
            "canton_status": c["Status"],
            # Weaker evidence than a current cantonal text: show a 'check with the canton' hint.
            "low_confidence": any(
                flag in (r["Status"] or "")
                for flag in ("pharmaSuisse only", "older cantonal text", "cantonal text is general")
            ),
            # Cantonal text and pharmaSuisse disagree (permission or details such as age).
            "conflict_with_pharmasuisse": r["pharmaSuisse 11.11.2026"] != raw
            or "prevails" in (r["Vaccine-specific note"] or ""),
        }
    national = sheet_dicts(wb["National_2027"])
    # Canton-level cells, kept verbatim so flags can quote them (cantons/flags.yaml).
    canton_cells = {
        k: {"general_conditions": c["General conditions"], "second_check": c["Second check"],
            "source": c["Source"], "source_url": c["Source URL"], "source_date": c["Source date"],
            "status": c["Status"]}
        for k, c in cantons.items()
    }
    data = {"rules": rules, "cantons": canton_cells, "national_2027": national}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "cantons.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
    log(f"{len(rules)} canton|vaccine rows -> {out_dir / 'cantons.json'}")
    return data


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else GENERATED)
