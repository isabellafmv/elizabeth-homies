"""Latency study for the counter assistant: does question -> answer stay under 30 s?

    python scripts/latency_study.py            # simulated model timings, ~5 min
    python scripts/latency_study.py --real     # adds a run against OpenRouter (needs OPENROUTER_API_KEY)

Every question goes through the REAL API in-process (FastAPI TestClient): POST
/api/assistant/prepare, then POST /api/assistant/ask, timed with a wall clock. Routing,
scrubbing, BM25 search, HMAC, the round loop, the time budget and the summary validation
all run for real. Only the response TIME of the two models is simulated (the local Ollama
rewrite in prepare, and the OpenRouter model in ask), because there is no key or local model
in the test environment; the chart says so. The questions contain no patient data
except one made-up name/date to exercise the scrubber.

Writes docs/latency-study/results.json and docs/latency-study/index.html (the chart).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs" / "latency-study"
LIMIT_S = 30.0

QUESTIONS = [
    ("de", "Warum wird die RSV-Impfung nicht vergütet?"),
    ("de", "Wie lange schützt die Gürtelrose-Impfung?"),
    ("de", "Welche Nebenwirkungen hat die Pneumokokken-Impfung?"),
    ("de", "Was ist der Unterschied zwischen PCV20 und PPV23?"),
    ("de", "Herr Rochat, geb. 02.08.1959: warum ist die Gürtelrose-Impfung erst ab 65 empfohlen?"),
    ("fr", "Pourquoi le vaccin contre le zona est-il recommandé dès 65 ans ?"),
    ("fr", "Quels sont les effets secondaires du vaccin contre la grippe ?"),
    ("it", "Perché il vaccino RSV non è rimborsato?"),
    ("it", "Quali sono gli effetti collaterali del vaccino contro l'herpes zoster?"),
    ("en", "Why is the RSV vaccine not reimbursed for non-pregnant adults?"),
    ("en", "What is the difference between the adjuvanted and the standard flu vaccine?"),
]

ANSWER = "Die Dokumente beschreiben das in dieser Passage [P1]."
# name, label, rewrite delay (s, None = layer 3 off), model delay per call (s, None = no model),
# model replies in order (last repeats)
SCENARIOS = [
    ("none", "No model (passages only)", None, None, []),
    ("typical", "Typical: 1 round, model 2 s", 1.0, 2.0, [ANSWER]),
    ("three_rounds", "3 rounds (2 searches), 4 s each", 1.0, 4.0, ["SEARCH: Impfung Empfehlung", "SEARCH: Impfung Dosen", ANSWER]),
    ("slow", "Slow model: 7.5 s per call, keeps searching", 1.0, 7.5, ["SEARCH: Impfung"]),
    ("worst", "Worst case: rewrite 7.9 s + slow model", 7.9, 7.5, ["SEARCH: Impfung"]),
    ("hanging", "Model never answers (cut off)", 1.0, 60.0, [ANSWER]),
]


def run_scenario(spec: tuple) -> list[dict]:
    name, label, rewrite_s, model_s, replies = spec
    os.environ["ASSISTANT_DETECTOR"] = "none"
    os.environ["ASSISTANT_REWRITER"] = "none" if rewrite_s is None else "ollama"
    os.environ["ASSISTANT_LLM"] = "none" if model_s is None and name != "real" else "openrouter"
    if name != "real":
        os.environ["OPENROUTER_API_KEY"] = "simulated"

    from fastapi.testclient import TestClient

    from api.main import app
    from assistant import llm, rewrite

    if rewrite_s is not None:
        def fake_ollama(url, body, timeout):
            time.sleep(rewrite_s)   # simulated local model time; the question comes back unchanged
            return {"response": json.loads(body)["prompt"].rsplit("Question: ", 1)[-1]}
        rewrite._post = fake_ollama

    calls = {"n": 0}
    if model_s is not None and name != "real":
        class FakeOpenRouter:
            def post(self, url, headers, body, timeout):
                calls["n"] += 1
                time.sleep(model_s)
                text = replies[min(calls["n"], len(replies)) - 1]
                return 200, {"model": "simulated", "choices": [{"message": {"content": text}}]}
        llm.UrllibTransport = FakeOpenRouter

    client = TestClient(app)
    rows = []
    for lang, q in QUESTIONS:
        calls["n"] = 0
        t0 = time.perf_counter()
        prep = client.post("/api/assistant/prepare", json={"question": q}).json()
        t1 = time.perf_counter()
        ask = client.post("/api/assistant/ask", json={"outgoing_text": prep["outgoing_text"],
                                                     "token": prep["token"]}).json()
        t2 = time.perf_counter()
        assert prep["route"] == "model", q
        outcome = ("summary" if ask.get("summary") else
                   "unavailable" if ask.get("summary_note") else
                   "no_passage" if not ask["citations"] else "passages")
        rows.append({"scenario": name, "label": label, "lang": lang, "question": q,
                     "prepare_s": round(t1 - t0, 3), "ask_s": round(t2 - t1, 3), "total_s": round(t2 - t0, 3),
                     "model_calls": calls["n"], "outcome": outcome, "shown_passages": len(ask["citations"])})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", action="store_true", help="also run against OpenRouter (OPENROUTER_API_KEY)")
    ap.add_argument("--scenario", help=argparse.SUPPRESS)   # internal: run one scenario, print JSON
    ap.add_argument("--render", action="store_true", help="only redraw index.html from results.json")
    args = ap.parse_args()
    if args.render:
        data = json.loads((OUT / "results.json").read_text())
        scen = list(dict.fromkeys((r["scenario"], r["label"]) for r in data["runs"]))
        (OUT / "index.html").write_text(render(data["meta"], data["runs"], scen), encoding="utf-8")
        return
    if args.scenario:
        spec = next(s for s in SCENARIOS + [("real", "Real OpenRouter call", None, None, [])] if s[0] == args.scenario)
        print("RESULT " + json.dumps(run_scenario(spec)))
        return
    specs = list(SCENARIOS)
    if args.real:
        if not os.environ.get("OPENROUTER_API_KEY"):
            sys.exit("--real needs OPENROUTER_API_KEY")
        specs.append(("real", "Real OpenRouter call", None, None, []))
    t0 = time.perf_counter()
    # one process per scenario, all in parallel (they mostly sleep); questions in order within each
    procs = [subprocess.Popen([sys.executable, __file__, "--scenario", s[0]], cwd=ROOT,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) for s in specs]
    results = []
    for s, pr in zip(specs, procs):
        out, _ = pr.communicate()
        line = next((ln for ln in out.splitlines() if ln.startswith("RESULT ")), None)
        if pr.returncode or line is None:
            sys.exit(f"scenario {s[0]} failed (exit {pr.returncode})")
        results += json.loads(line[len("RESULT "):])
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip()
    if subprocess.run(["git", "status", "--porcelain", "--", "assistant", "api"], cwd=ROOT,
                      capture_output=True, text=True).stdout.strip():
        commit += " + uncommitted changes in assistant/ or api/"
    from assistant import llm, rewrite
    meta = {"date": dt.datetime.now().isoformat(timespec="seconds"), "commit": commit,
            "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
            "limit_s": LIMIT_S, "budget_s": llm.BUDGET_S, "call_timeout_s": llm.TIMEOUT_S,
            "rewrite_timeout_s": rewrite.TIMEOUT_S, "questions": len(QUESTIONS),
            "wall_s": round(time.perf_counter() - t0, 1),
            "simulated": "model and rewrite response times (sleep); everything else real"}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps({"meta": meta, "runs": results}, ensure_ascii=False, indent=1))
    (OUT / "index.html").write_text(render(meta, results, [s[:2] for s in specs]), encoding="utf-8")
    worst = max(results, key=lambda r: r["total_s"])
    print(f"{len(results)} runs in {meta['wall_s']} s; slowest {worst['total_s']} s ({worst['scenario']}); "
          f"all under {LIMIT_S:.0f} s: {all(r['total_s'] < LIMIT_S for r in results)}")
    for name, label in [s[:2] for s in specs]:
        t = [r["total_s"] for r in results if r["scenario"] == name]
        print(f"  {name:13} median {statistics.median(t):6.2f}  max {max(t):6.2f}")


def render(meta: dict, runs: list[dict], scen: list[tuple[str, str]]) -> str:
    """Self-contained HTML: a dot strip per scenario (one dot = one question, end-to-end
    seconds), the 30 s limit and the configured cap as reference lines, hover details,
    and the same numbers as a table."""
    W, left, right, rowh, top = 860, 290, 70, 46, 34
    xmax = 32.0
    x = lambda s: left + (W - left - right) * s / xmax
    H = top + rowh * len(scen) + 40
    cap = meta["rewrite_timeout_s"] + meta["budget_s"]
    svg = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d" class="chart">']
    for s in range(0, 31, 5):  # recessive grid + axis labels
        svg.append(f'<line x1="{x(s):.1f}" x2="{x(s):.1f}" y1="{top - 6}" y2="{H - 34}" class="grid"/>')
        svg.append(f'<text x="{x(s):.1f}" y="{H - 16}" class="tick" text-anchor="middle">{s} s</text>')
    svg.append(f'<line x1="{x(cap):.1f}" x2="{x(cap):.1f}" y1="{top - 10}" y2="{H - 34}" class="cap"/>')
    svg.append(f'<text x="{x(cap) - 4:.1f}" y="{top - 16}" class="ref" text-anchor="end">'
               f'configured cap {cap:g} s</text>')
    svg.append(f'<line x1="{x(LIMIT_S):.1f}" x2="{x(LIMIT_S):.1f}" y1="{top - 10}" y2="{H - 34}" class="limit"/>')
    svg.append(f'<text x="{x(LIMIT_S) + 4:.1f}" y="{top - 16}" class="ref strong">30 s limit</text>')
    for i, (name, label) in enumerate(scen):
        cy = top + rowh * i + rowh / 2
        rs = [r for r in runs if r["scenario"] == name]
        svg.append(f'<text x="{left - 14}" y="{cy + 4:.1f}" class="row" text-anchor="end">{esc(label)}</text>')
        svg.append(f'<line x1="{left}" x2="{W - right}" y1="{cy:.1f}" y2="{cy:.1f}" class="lane"/>')
        for j, r in enumerate(rs):
            jitter = ((j % 5) - 2) * 3.2
            tip = (f'{r["question"]} | total {r["total_s"]:.2f} s = prepare {r["prepare_s"]:.2f} s + ask '
                   f'{r["ask_s"]:.2f} s | model calls {r["model_calls"]} | {r["outcome"]}')
            svg.append(f'<circle cx="{x(r["total_s"]):.1f}" cy="{cy + jitter:.1f}" r="4.5" class="dot" '
                       f'tabindex="0" data-tip="{esc(tip)}"><title>{esc(tip)}</title></circle>')
        mx, mn = max(r["total_s"] for r in rs), min(r["total_s"] for r in rs)
        if mx > 15:   # label left of the dots, clear of the reference lines on the right
            svg.append(f'<text x="{x(mn) - 10:.1f}" y="{cy + 4:.1f}" class="val" text-anchor="end">max {mx:.1f} s</text>')
        else:
            svg.append(f'<text x="{x(mx) + 10:.1f}" y="{cy + 4:.1f}" class="val">max {mx:.1f} s</text>')
    svg.append("</svg>")

    rows = []
    for name, label in scen:
        rs = [r for r in runs if r["scenario"] == name]
        t = [r["total_s"] for r in rs]
        outcomes = ", ".join(f"{o} {sum(r['outcome'] == o for r in rs)}"
                             for o in dict.fromkeys(r["outcome"] for r in rs))
        rows.append(f"<tr><td>{esc(label)}</td><td>{len(rs)}</td><td>{min(t):.2f}</td>"
                    f"<td>{statistics.median(t):.2f}</td><td><b>{max(t):.2f}</b></td>"
                    f"<td>{max(r['prepare_s'] for r in rs):.2f}</td><td>{max(r['ask_s'] for r in rs):.2f}</td>"
                    f"<td>{max(r['model_calls'] for r in rs)}</td><td>{esc(outcomes)}</td></tr>")
    worst = max(r["total_s"] for r in runs)
    ok = all(r["total_s"] < LIMIT_S for r in runs)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Counter assistant: latency study</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
.viz-root {{ color-scheme: light; --surface-1:#ffffff; --text-primary:#191919; --text-secondary:#666666;
  --grid:#e6e6e6; --series-1:#257de0; --limit:#191919; }}
@media (prefers-color-scheme: dark) {{ :root:where(:not([data-theme="light"])) .viz-root {{ color-scheme: dark;
  --surface-1:#191919; --text-primary:#efefef; --text-secondary:#9c9c9c; --grid:#333333; --series-1:#338ced;
  --limit:#efefef; }} }}
:root[data-theme="dark"] .viz-root {{ color-scheme: dark; --surface-1:#191919; --text-primary:#efefef;
  --text-secondary:#9c9c9c; --grid:#333333; --series-1:#338ced; --limit:#efefef; }}
body {{ margin:0; min-height:100vh; }}
.viz-root {{ background:var(--surface-1); color:var(--text-primary); font:14px/1.45 system-ui, sans-serif; }}
.wrap {{ padding:24px 28px; max-width:920px; }}
h1 {{ font-size:20px; margin:0 0 4px; }} .sub {{ color:var(--text-secondary); margin:0 0 14px; }}
.chart {{ width:100%; height:auto; overflow:visible; }}
.grid {{ stroke:var(--grid); stroke-width:1; }} .lane {{ stroke:var(--grid); stroke-width:1; }}
.tick, .val {{ fill:var(--text-secondary); font-size:12px; }} .row {{ fill:var(--text-primary); font-size:13px; }}
.ref {{ fill:var(--text-secondary); font-size:12px; }} .ref.strong {{ fill:var(--text-primary); font-weight:600; }}
.limit {{ stroke:var(--limit); stroke-width:2; }} .cap {{ stroke:var(--text-secondary); stroke-width:1.5; stroke-dasharray:4 4; }}
.dot {{ fill:var(--series-1); stroke:var(--surface-1); stroke-width:2; cursor:default; }}
.dot:hover, .dot:focus {{ r:6.5; outline:none; }}
#tip {{ position:fixed; pointer-events:none; background:var(--text-primary); color:var(--surface-1); padding:6px 9px;
  border-radius:6px; font-size:12px; max-width:380px; display:none; }}
table {{ border-collapse:collapse; margin-top:18px; font-size:13px; width:100%; }}
th, td {{ text-align:right; padding:4px 8px; border-bottom:1px solid var(--grid); }}
th:first-child, td:first-child, th:last-child, td:last-child {{ text-align:left; }}
th {{ color:var(--text-secondary); font-weight:600; }}
.note {{ color:var(--text-secondary); font-size:12.5px; margin-top:14px; }}
.verdict {{ font-weight:600; }}
</style></head>
<body class="viz-root"><div class="wrap">
<h1 id="t">Question → answer stays under 30 s</h1>
<p class="sub" id="d">End-to-end time of the counter assistant (prepare + ask), one dot per question,
{meta['questions']} questions in DE/FR/IT/EN per scenario. <span class="verdict">Slowest of all
{len(runs)} runs: {worst:.1f} s — {'all under' if ok else 'NOT all under'} 30 s.</span></p>
{''.join(svg)}
<div id="tip" role="tooltip"></div>
<table><thead><tr><th>Scenario</th><th>n</th><th>min s</th><th>median s</th><th>max s</th>
<th>prepare max</th><th>ask max</th><th>model calls</th><th>outcome</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<p class="note"><b>Simulated:</b> {esc(meta['simulated'])}. Real: the API (FastAPI, in-process), routing,
scrubbing, BM25 search, HMAC, the round loop with its time budget, the hard cut-off, the summary validation.
Limits: rewrite {meta['rewrite_timeout_s']:g} s, model {meta['call_timeout_s']:g} s per call and
{meta['budget_s']:g} s for all rounds → configured cap {cap:g} s. "unavailable" = passages shown with
"summary unavailable" (time ran out or the model did not answer).
Run {esc(meta['date'])}, commit {esc(meta['commit'])}, {esc(meta['machine'])}.
Reproduce: <code>python scripts/latency_study.py</code> (add <code>--real</code> with an OpenRouter key).</p>
</div>
<script>
const tip = document.getElementById('tip');
const show = (e, el) => {{ tip.textContent = el.dataset.tip; tip.style.display = 'block';
  const r = el.getBoundingClientRect(); tip.style.left = Math.min(r.right + 10, innerWidth - 400) + 'px';
  tip.style.top = (r.top - 8) + 'px'; }};
document.querySelectorAll('.dot').forEach(el => {{
  el.querySelector('title')?.remove();
  el.addEventListener('mouseenter', e => show(e, el)); el.addEventListener('focus', e => show(e, el));
  el.addEventListener('mouseleave', () => tip.style.display = 'none');
  el.addEventListener('blur', () => tip.style.display = 'none'); }});
</script></body></html>
"""


def esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


if __name__ == "__main__":
    main()
