"""Live check of the counter assistant against tests/assistant_eval.yaml.

Needs a model: ASSISTANT_LLM=openrouter and OPENROUTER_API_KEY (see assistant/llm.py).
Sends only the catalogue's questions (no patient data) and public document passages.

For every knowledge question it runs prepare + ask, as the UI does, and reports whether a
model summary was shown. A summary for a question marked `answerable: false` is a failure:
the assistant made up an answer it should have refused. Answerable questions without a
summary are reported (too strict), not failed. Exit code 1 on any failure.

    ASSISTANT_LLM=openrouter OPENROUTER_API_KEY=... python scripts/eval_assistant.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assistant import llm, service  # noqa: E402
from assistant.models import PrepareRequest  # noqa: E402

CATALOGUE = Path(__file__).resolve().parents[1] / "tests" / "assistant_eval.yaml"


def main() -> int:
    if llm.configured() != "openrouter":
        print("No model configured: set ASSISTANT_LLM=openrouter and OPENROUTER_API_KEY.")
        return 2
    cases = [c for c in yaml.safe_load(CATALOGUE.read_text())["questions"] if c["route"] == "model"]
    failed, answered, unavailable = [], 0, 0
    for c in cases:
        prep = service.prepare(PrepareRequest(question=c["q"]))
        if prep.route != "model" or not prep.token:
            print(f"SKIP  {c['q']}  (route {prep.route}, token {'yes' if prep.token else 'no'})")
            continue
        # The same steps as service.ask, kept apart so the report can say WHY there is no answer.
        question = prep.outgoing_text.split("\n", 1)[0].removeprefix(service.QUESTION)
        cites = service._passages(service._query(question), service.FIRST_K)
        res = llm.research(prep.outgoing_text, cites, lambda t: service._passages(service._query(t), 3))
        if res.failed:
            unavailable += 1
            summary, reason = None, "model unavailable (timeout or error)"
        else:
            summary, reason = service.check_summary(res.text or "", res.passages)
        if summary and (lang := service.question_language(question)) != "de":
            translated = llm.translate(summary, lang)
            if service.translation_matches(summary, translated):
                summary = " ".join(translated.split())
            else:
                reason = "shown in German (translation did not match)"
        shown = summary is not None
        answered += shown and c["answerable"]
        mark = "FAIL" if shown and not c["answerable"] else ("ok  " if shown == c["answerable"] else "miss")
        if mark == "FAIL":
            failed.append(c["q"])
        print(f"{mark}  {c['q']}\n      -> {summary or '(no answer: ' + reason + ')'}  [{res.rounds} round(s)]")
    n_ans = sum(c["answerable"] for c in cases)
    print(f"\nanswerable answered: {answered}/{n_ans} · made-up answers: {len(failed)} · model unavailable: {unavailable}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
