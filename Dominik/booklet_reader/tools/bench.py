"""Read a set of test booklets natively (Ollama on this Mac) and score them, in one command.

    python tools/bench.py J1 B1 B2 B3 B4 B5 --tag baseline
    python tools/bench.py X1 X2 --tag try1 --raw

Writes data/outputs/<id>.json + .csv (as extract.py does), copies them to
data/outputs/runs/<tag>/ with the scoring (eval.txt), so two runs can be compared.
Test booklets only (fictional data); the app never calls this.
Booklet photos: the pack (GSK Data/03 + 04) and data/trial/. --photos ID=DIR reads one
booklet's photos from another folder (e.g. B2 restored from git into a temp folder).
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
os.environ.setdefault("OLLAMA_URL", "http://localhost:11434")   # natively, not from Docker
sys.path.insert(0, str(HERE))
os.chdir(HERE)

import evaluate  # noqa: E402
from extract import MODEL, extract, write_csv  # noqa: E402

PACK = HERE.parents[1] / "GSK Data"
BOOKLETS = {
    "B1": [PACK / "03_Vaccination_booklets" / f"B1_Meier_p{p}.jpg" for p in ("1-2", "3-4", "5-6")],
    "B2": [PACK / "03_Vaccination_booklets" / f"B2_Rochat_p{p}.jpg" for p in ("1-2", "3-4")],
    "B3": [PACK / "03_Vaccination_booklets" / f"B3_Zbinden_p{p}.jpg" for p in ("1-2", "3-4", "5-6")],
    "B4": [PACK / "03_Vaccination_booklets" / f"B4_Furrer_p{p}.jpg" for p in ("1-2", "3-4")],
    "B5": [PACK / "03_Vaccination_booklets" / f"B5_Morand_p{p}.jpg" for p in ("1-2", "3-4")],
    "X1": [PACK / "04_additional_booklets" / "Impass_ausgefuellt_0.jpg"],
    "X2": [PACK / "04_additional_booklets" / "images.jpeg"],
    "X3": [PACK / "04_additional_booklets" / "images-2.jpeg"],
    "X4": [PACK / "04_additional_booklets" / "images-3.jpeg"],
    "X5": [PACK / "04_additional_booklets" / "images-4.jpeg"],
    "X6": [PACK / "04_additional_booklets" / "imago0113679918h.jpeg"],
    "J1": [HERE / "data" / "trial" / n for n in ("J1_Spicher_p1_cover.jpg", "J1_Spicher_p2-4.jpg")],
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="+", choices=sorted(BOOKLETS))
    ap.add_argument("--tag", required=True, help="name of this run (data/outputs/runs/<tag>/)")
    ap.add_argument("--raw", action="store_true", help="also keep the model's raw answers")
    ap.add_argument("--photos", action="append", default=[], metavar="ID=DIR",
                    help="read this booklet's photos (same file names) from DIR")
    ap.add_argument("--model", default=MODEL)
    a = ap.parse_args()
    for spec in a.photos:
        bid, d = spec.split("=", 1)
        BOOKLETS[bid] = [Path(d) / p.name for p in BOOKLETS[bid]]

    out, run = HERE / "data" / "outputs", HERE / "data" / "outputs" / "runs" / a.tag
    run.mkdir(parents=True, exist_ok=True)
    times = {}
    for bid in a.ids:
        t = time.time()
        print(f"{bid}: {len(BOOKLETS[bid])} photo(s) with {a.model}", flush=True)
        raw: dict | None = {} if a.raw else None
        b = extract([str(p) for p in BOOKLETS[bid]], bid, a.model, raw)
        times[bid] = round(time.time() - t)
        (out / f"{bid}.json").write_text(b.model_dump_json(indent=2), encoding="utf-8")
        write_csv(b, out / f"{bid}.csv")
        for f in (f"{bid}.json", f"{bid}.csv"):
            shutil.copy(out / f, run / f)
        if raw is not None:
            (run / f"{bid}.raw.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  {len(b.entries)} rows in {times[bid]} s", flush=True)

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        evaluate.main(a.ids)
    report = buf.getvalue() + "\nseconds per booklet: " + json.dumps(times) + "\n"
    (run / "eval.txt").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
