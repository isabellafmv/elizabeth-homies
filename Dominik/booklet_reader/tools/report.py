"""Results page: each booklet photo next to the rows the reader extracted from it.

    python3 tools/report.py && open data/outputs/report.html

Local file only (photos are embedded; data/ is not committed). Cells are coloured by
score, hover shows the model's alternatives and the notes, and every value is compared
with ground_truth/ so mistakes stand out.
"""
from __future__ import annotations

import argparse
import base64
import csv
import json
import re
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW_BELOW = 0.90


def load_gt():
    pats = {r["booklet_id"]: r for r in csv.DictReader(open(ROOT / "ground_truth/patients.csv", encoding="utf-8"))}
    rows: dict[str, list[dict]] = {}
    for r in csv.DictReader(open(ROOT / "ground_truth/entries.csv", encoding="utf-8")):
        rows.setdefault(r["booklet_id"], []).append(r)
    return pats, rows


def match_rows(got: list[dict], exp: list[dict]):
    """-> list of (got | None, expected | None), same logic as evaluate.py."""
    used, pairs = set(), []
    for er in exp:
        cands = [i for i, g in enumerate(got) if g["page"] == int(er["page"]) and i not in used]
        pick = next((i for i in cands if got[i]["date_iso"] == er["date_iso"]), None)
        if pick is None:
            pick = next((i for i in cands if got[i]["date_raw"] == er["date_raw"]), None)
        taken = lambda i: any(got[i]["date_iso"] == x["date_iso"] for x in exp)  # belongs to another row
        if pick is None and er["vaccine_code"]:
            pick = next((i for i in cands if got[i]["vaccine_code"] == er["vaccine_code"] and not taken(i)), None)
        if pick is None:
            pick = next((i for i in cands if got[i]["row"] == int(er["row"]) and not taken(i)), None)
        if pick is not None:
            used.add(pick)
        pairs.append((got[pick] if pick is not None else None, er))
    pairs += [(g, None) for i, g in enumerate(got) if i not in used]
    return pairs


def level(conf: dict | None) -> str:
    if not conf or conf.get("score") is None:
        return "na"
    if conf.get("needs_review") or conf["score"] < REVIEW_BELOW:
        return "low" if conf["score"] < 0.7 else "mid"
    return "ok"


def tip(conf: dict | None) -> str:
    if not conf:
        return ""
    parts = [f"score {conf.get('score')}  (model {conf.get('p_model')} × checks {conf.get('p_check')})"]
    if conf.get("weakest"):
        parts.append(f"least sure about: {conf['weakest']!r}")
    if conf.get("alternatives"):
        parts.append("alternatives: " + ", ".join(f"{a['text']!r} {a['p']:.0%}" for a in conf["alternatives"]))
    parts += conf.get("notes") or []
    return escape("\n".join(parts), quote=True)


def cell(main: str | None, sub: str | None, conf: dict | None, wrong: str | None = None) -> str:
    lv = level(conf)
    score = f'<span class="score {lv}">{conf["score"]:.2f}</span>' if conf and conf.get("score") is not None else ""
    body = f'<div class="main">{escape(main or "—")}</div>'
    if sub:
        body += f'<div class="sub">{escape(sub)}</div>'
    if wrong is not None:
        body += f'<div class="expected">expected: {escape(wrong or "—")}</div>'
    cls = f"c {lv}" + (" wrong" if wrong is not None else "")
    return f'<td class="{cls}" title="{tip(conf)}">{score}{body}</td>'


def row_html(g: dict | None, e: dict | None) -> str:
    if g is None:
        return (f'<tr class="missing"><td>p{e["page"]}·{e["row"]}</td><td colspan="7">'
                f'<b>Not found by the reader:</b> {escape(e["date_raw"])} · {escape(e["vaccine_raw"])} '
                f'→ {escape(e["vaccine_code"] or "?")}</td></tr>')
    c = g["confidence"]
    date_wrong = vac_wrong = None
    if e is not None:
        exp_d = e["date_iso"] if e["date_precision"] == "day" else None
        got_d = g["date_iso"] if g["date_precision"] == "day" else None
        if exp_d != got_d:
            date_wrong = f'{e["date_raw"]} ({e["date_precision"]})'
        if (g["vaccine_code"] or "") != (e["vaccine_code"] or ""):
            vac_wrong = f'{e["vaccine_raw"]} → {e["vaccine_code"] or "unidentified"}'
    prec = "" if g["date_precision"] == "day" else f' · {g["date_precision"]} only'
    review = any(x.get("needs_review") for x in c.values())
    status = ('<span class="pill bad">skipped?</span>' if "possibly_skipped" in g["flags"] else
              '<span class="pill bad">extra row</span>' if e is None else
              '<span class="pill bad">mismatch</span>' if (date_wrong or vac_wrong) else
              '<span class="pill warn">check</span>' if review else '<span class="pill good">ok</span>')
    flags = "".join(f'<span class="flag">{escape(f.replace("_", " "))}</span>' for f in g["flags"])
    return (
        f'<tr class="{"review" if review else ""}"><td class="pos">p{g["page"]}·{g["row"]}<br>{status}</td>'
        + cell(g["date_raw"], (g["date_iso"] or "unreadable") + prec
               + "".join(f" · or {o}" for o in g.get("date_other_readings") or []), c.get("date"), date_wrong)
        + cell(g["vaccine_code"] or "unidentified",
               f'{g["vaccine_raw"] or ""}' + (f' · {g["product"]}' if g["product"] else ""), c.get("vaccine"), vac_wrong)
        + cell(g["source"], None, c.get("source"))
        + cell(g["lot"], f'EXP {g["expiry_raw"]}' if g["expiry_raw"] else None, c.get("lot"))
        + cell(g["dose_note"], None, c.get("dose_note"))
        + cell(g["stamp"], None, c.get("stamp"))
        + f'<td class="flags">{flags}</td></tr>'
    )


def patient_html(p: dict, gp: dict | None) -> str:
    c = p.get("confidence", {})
    def item(label, val, key, exp=None):
        conf = c.get(key)
        if val in (None, "", "unknown", "— → ?"):
            # Not read at all: grey, not "unsure" red. Show the reference value as a hint.
            hint = f'<span class="hint">reference: {escape(exp)}</span>' if exp else ""
            return (f'<div class="pf notread" title="{tip(conf) or "nothing was read for this field"}">'
                    f'<span class="lbl">{label}</span><span class="val">not read</span>{hint}</div>')
        wrong = exp is not None and str(val) != exp
        lv = "wrong" if wrong else level(conf)
        return (f'<div class="pf {lv}" title="{tip(conf)}"><span class="lbl">{label}</span>'
                f'<span class="val">{escape(str(val))}</span>'
                + (f'<span class="expected">expected: {escape(exp)}</span>' if wrong else "") + "</div>")
    gp = gp or {}
    return ('<div class="patient">'
            + item("Name", p.get("last_name"), "last_name", gp.get("last_name"))
            + item("First name", p.get("first_name"), "first_name", gp.get("first_name"))
            + item("Date of birth", p.get("date_of_birth"), "date_of_birth", gp.get("date_of_birth"))
            + item("Age (5.12.2026)", p.get("age_years"), "date_of_birth")
            + item("Sex", p.get("sex"), "sex", gp.get("sex"))
            + item("Canton (hint)", f'{p.get("city") or "—"} → {p.get("canton") or "?"}', "postcode_city",
                   None if not gp else f'{gp["city"]} → {gp["canton"]}')
            + item("Allergies", p.get("allergies_raw"), "allergies", gp.get("allergies_raw") or None)
            + "</div>")


def views(paths: list[Path]) -> list[tuple[str, str]]:
    """Photos as (name, data URI), one per photo the reader saw: a PDF gives one image per
    page (same order and numbering as extract.load_photos)."""
    out = []
    for p in paths:
        if p.suffix.lower() != ".pdf":
            mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
            out.append((p.name, f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()))
            continue
        import pymupdf   # pip install pymupdf (in requirements.txt)
        doc = pymupdf.open(p)
        for i, page in enumerate(doc):
            png = page.get_pixmap(dpi=110).tobytes("png")
            out.append((f"{p.name} · page {i + 1}", "data:image/png;base64," + base64.b64encode(png).decode()))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default=str(ROOT / "../../GSK Data/03_Vaccination_booklets"))
    ap.add_argument("--extra-images", default=str(ROOT / "../../GSK Data/04_additional_booklets"))
    ap.add_argument("--outputs", default=str(ROOT / "data/outputs"))
    a = ap.parse_args()
    out_dir, img_dir = Path(a.outputs), Path(a.images)
    pats, gt = load_gt()

    tabs, sections = [], []
    for jf in sorted(out_dir.glob("[BX]*.json")):
        b = json.loads(jf.read_text(encoding="utf-8"))
        bid = b["booklet_id"]
        pairs = match_rows(b["entries"], gt.get(bid, []))
        n_wrong = sum(1 for g, e in pairs if g is None or e is None or
                      (g["vaccine_code"] or "") != (e["vaccine_code"] or "") or
                      (g["date_iso"] if g["date_precision"] == "day" else None) !=
                      (e["date_iso"] if e["date_precision"] == "day" else None))
        n_review = sum(1 for g, _ in pairs if g and any(x.get("needs_review") for x in g["confidence"].values()))
        p = b["patient"]
        tabs.append(f'<button data-b="{bid}">{bid} {escape(p.get("last_name") or "")}'
                    f'<small>{len(b["entries"])} rows · {n_review} check · '
                    f'<span class="{"bad" if n_wrong else "good"}">{n_wrong} off</span></small></button>')
        photos = []
        imgs = sorted(img_dir.glob(f"{bid}_*.jpg")) or \
            [Path(a.extra_images) / n for n in dict.fromkeys(e["image"] for e in gt.get(bid, []))]
        for photo, (img_name, src) in enumerate(views(imgs)):
            # A photo shows one to three pages (extract.py): read rows by their photo; a
            # reference row the reader missed sits on the photo its image column names.
            rows = [(g, e) for g, e in pairs
                    if (g.get("photo") == photo if g else (e or {}).get("image") == img_name)]
            rows.sort(key=lambda ge: (int((ge[0] or ge[1])["page"]), int((ge[0] or ge[1])["row"])))
            photos.append(
                f'<div class="photo"><div class="left"><div class="imgwrap"><img src="{src}" alt="{img_name}" '
                f'onclick="this.parentElement.classList.toggle(\'zoom\')"></div><div class="cap">{img_name} · '
                f'click to zoom</div></div><div class="right"><table><thead><tr><th></th><th>Date</th>'
                f'<th>Vaccine</th><th>Source</th><th>Lot</th><th>Dose</th><th>Stamp</th><th>Flags</th></tr></thead>'
                f'<tbody>{"".join(row_html(g, e) for g, e in rows) or "<tr><td colspan=8 class=empty>No rows on these pages</td></tr>"}'
                f'</tbody></table></div></div>')
        sections.append(f'<section id="{bid}"><h2>{bid} · {escape(p.get("first_name") or "")} '
                        f'{escape(p.get("last_name") or "")} <span class="lang">{b["language"].upper()}</span></h2>'
                        + patient_html(p, pats.get(bid)) + "".join(photos) + "</section>")

    html = TEMPLATE.replace("{{TABS}}", "".join(tabs)).replace("{{SECTIONS}}", "".join(sections))
    out = out_dir / "report.html"
    out.write_text(html, encoding="utf-8")
    print(f"-> {out}")


TEMPLATE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Booklet reader – results</title><style>
:root{--ok:#1a7f4b;--okbg:#e8f5ee;--mid:#9a6700;--midbg:#fff6dd;--low:#b42318;--lowbg:#fdecea;--line:#e3e5e8;--ink:#1d2430;--muted:#6b7280}
*{box-sizing:border-box}body{margin:0;font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--ink);background:#f6f7f9}
header{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid var(--line);padding:10px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header h1{font-size:16px;margin:0 12px 0 0}.tabs{display:flex;gap:6px;flex-wrap:wrap}
.tabs button{border:1px solid var(--line);background:#fff;border-radius:8px;padding:6px 12px;cursor:pointer;font:inherit;text-align:left}
.tabs button small{display:block;color:var(--muted);font-size:11px}.tabs button.on{border-color:var(--ink);background:var(--ink);color:#fff}.tabs button.on small{color:#cfd4dc}
.legend{margin-left:auto;display:flex;gap:10px;font-size:12px;color:var(--muted);align-items:center}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;vertical-align:-1px}
main{padding:16px 20px}section{display:none}section.on{display:block}
h2{font-size:18px;margin:4px 0 12px}.lang{font-size:11px;border:1px solid var(--line);border-radius:4px;padding:1px 5px;color:var(--muted);vertical-align:3px}
.patient{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px}
.pf{background:#fff;border:1px solid var(--line);border-left:4px solid var(--line);border-radius:6px;padding:6px 10px;min-width:120px}
.pf .lbl{display:block;font-size:11px;color:var(--muted)}.pf .val{font-weight:600}
.pf.ok{border-left-color:var(--ok)}.pf.mid{border-left-color:var(--mid);background:var(--midbg)}.pf.low{border-left-color:var(--low);background:var(--lowbg)}
.pf.wrong{border-left-color:var(--low);box-shadow:inset 0 0 0 1px var(--low)}
.pf.notread{border-left-color:#c4c8cf;background:#f1f2f4;color:var(--muted)}.pf.notread .val{font-weight:500;font-style:italic}
.hint{display:block;font-size:11px;color:var(--muted)}
.photo{display:grid;grid-template-columns:minmax(360px,44%) 1fr;gap:16px;margin-bottom:24px;align-items:start}
.left{position:sticky;top:76px}.imgwrap{background:#fff;border:1px solid var(--line);border-radius:8px;overflow:auto;max-height:calc(100vh - 110px)}
.imgwrap img{display:block;width:100%;cursor:zoom-in}.imgwrap.zoom img{width:220%;cursor:zoom-out}
.cap{font-size:11px;color:var(--muted);margin-top:4px}
table{width:100%;border-collapse:separate;border-spacing:0;background:#fff;border:1px solid var(--line);border-radius:8px;overflow:hidden}
th{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);text-align:left;padding:8px;border-bottom:1px solid var(--line);background:#fafbfc}
td{padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}tr:last-child td{border-bottom:0}
td.pos{white-space:nowrap;color:var(--muted);font-size:12px}
td.c{position:relative;cursor:help}td.c .main{font-weight:600}td.c .sub{font-size:12px;color:var(--muted)}
td.c.mid{background:var(--midbg)}td.c.low{background:var(--lowbg)}
td.c.wrong{box-shadow:inset 3px 0 0 var(--low)}.expected{font-size:12px;color:var(--low);font-weight:600}
.score{float:right;font-size:11px;font-variant-numeric:tabular-nums;border-radius:4px;padding:0 4px;margin-left:6px}
.score.ok{color:var(--ok);background:var(--okbg)}.score.mid{color:var(--mid)}.score.low{color:var(--low)}
.pill{display:inline-block;font-size:10px;font-weight:700;border-radius:999px;padding:1px 7px;margin-top:3px;text-transform:uppercase}
.pill.good{background:var(--okbg);color:var(--ok)}.pill.warn{background:var(--midbg);color:var(--mid)}.pill.bad{background:var(--lowbg);color:var(--low)}
.flag{display:inline-block;font-size:11px;background:#eef0f3;border-radius:4px;padding:1px 6px;margin:0 3px 3px 0;white-space:nowrap}
tr.missing td{background:repeating-linear-gradient(45deg,#fff,#fff 6px,#fdf1f0 6px,#fdf1f0 12px);color:var(--low)}
.good{color:var(--ok)}.bad{color:var(--low)}.empty{color:var(--muted);text-align:center}
</style></head><body>
<header><h1>Booklet reader · results</h1><div class="tabs">{{TABS}}</div>
<div class="legend"><span><i style="background:var(--okbg);border:1px solid var(--ok)"></i>sure</span>
<span><i style="background:var(--midbg);border:1px solid var(--mid)"></i>check</span>
<span><i style="background:var(--lowbg);border:1px solid var(--low)"></i>unsure</span>
<span><i style="background:var(--low)"></i>differs from reference</span>
<span><i style="background:#f1f2f4;border:1px solid #c4c8cf"></i>not read</span><span>hover a cell for alternatives</span></div></header>
<main>{{SECTIONS}}</main>
<script>
const bs=[...document.querySelectorAll('.tabs button')];
function show(id){bs.forEach(b=>b.classList.toggle('on',b.dataset.b===id));
document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id===id));history.replaceState(null,'','#'+id)}
bs.forEach(b=>b.onclick=()=>show(b.dataset.b));show((location.hash||'#'+(bs[0]&&bs[0].dataset.b)).slice(1));
</script></body></html>"""

if __name__ == "__main__":
    main()
