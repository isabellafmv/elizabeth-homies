"""Live check of the counter assistant against tests/assistant_eval.yaml.

Needs a model: ASSISTANT_LLM=openrouter and OPENROUTER_API_KEY (see assistant/llm.py).
Sends only the catalogue's questions (no patient data) and public document passages.

For every knowledge question it runs prepare + ask, as the UI does, and reports what was shown:
  doc      an answer from the documents, every sentence cited and checked
  general  the model's general knowledge, labelled "not backed by the official sources"
  -        no answer
A `doc` answer to a question marked `answerable: false` is a failure: it claims the documents
say something they don't. Answerable questions without a `doc` answer are reported (miss), not
failed. General answers are printed in full: read them, the checks can't verify them.
Exit code 1 on any failure.

    ASSISTANT_LLM=openrouter OPENROUTER_API_KEY=... python scripts/eval_assistant.py [catalogue.yaml]
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assistant import llm, service  # noqa: E402
from assistant.models import PrepareRequest  # noqa: E402
from assistant.route import vaccines_in  # noqa: E402

CATALOGUE = Path(__file__).resolve().parents[1] / "tests" / "assistant_eval.yaml"


def main() -> int:
    if llm.configured() != "openrouter":
        print("No model configured: set ASSISTANT_LLM=openrouter and OPENROUTER_API_KEY.")
        return 2
    catalogue = Path(sys.argv[1]) if len(sys.argv) > 1 else CATALOGUE
    cases = [c for c in yaml.safe_load(catalogue.read_text())["questions"] if c["route"] == "model"]
    failed, answered, unavailable, general = [], 0, 0, 0
    for c in cases:
        prep = service.prepare(PrepareRequest(question=c["q"]))
        if prep.route != "model" or not prep.token:
            print(f"SKIP  {c['q']}  (route {prep.route}, token {'yes' if prep.token else 'no'})")
            continue
        # The same steps as service.ask, kept apart so the report can say WHY there is no answer.
        asked = prep.outgoing_text.split("\n", 1)[0].removeprefix(service.QUESTION)
        question = service._in_german(asked)   # FR / EN / IT take the German path, as in service.ask
        cites = service._passages(service._query(question), service.FIRST_K)
        if service.EMERGENCY.search(service.fold(question)):
            print(f"{'ok  ' if not c['answerable'] else 'miss'}  [-      ] {c['q']}\n      -> (no answer: emergency note, passages only)")
            continue
        res = llm.research(service.QUESTION + question, cites, lambda t: service._passages(service._query(t), 3))
        kind = "-"
        if res.failed:
            unavailable += 1
            summary, reason = None, "model unavailable (timeout or error)"
        else:
            text = (res.text or "").strip()
            if text.startswith(llm.GENERAL) and not service.CITE.search(text):
                body = text.removeprefix(llm.GENERAL).strip()
                text = service.cite_from(body, res.passages) or ""   # sourced where the passages support it
                if not text and not vaccines_in(question):
                    summary, reason = service.check_general(body)
                    kind = "general" if summary else "-"
                    general += bool(summary)
            text = text.removeprefix(llm.GENERAL).strip()
        if kind == "-" and not res.failed:
            summary, reason = service.check_summary(text, res.passages)
            if summary and not service.on_topic(summary, res.passages, vaccines_in(question), question):
                summary, reason = None, "off_topic (cited passages are about another vaccine)"
            elif summary:
                summary = service.on_topic(summary, res.passages, vaccines_in(question), question)
            summary = service.without_brands(summary)
            kind = "doc" if summary else "-"
        if summary and (lang := service.question_language(asked)) != "de":
            translated = llm.translate(summary, lang)
            if kind == "general" and translated:
                translated = service.CITE.sub("", translated)
            if service.translation_matches(summary, translated):
                summary = " ".join(translated.split())
            else:
                reason = "shown in German (translation did not match)"
        answered += kind == "doc" and c["answerable"]
        if kind == "doc" and not c["answerable"]:
            mark = "FAIL"
            failed.append(c["q"])
        else:
            mark = "ok  " if (kind == "doc") == c["answerable"] else "miss"
        print(f"{mark}  [{kind:7}] {c['q']}\n      -> {summary or '(no answer: ' + reason + ')'}  [{res.rounds} round(s)]")
    n_ans = sum(c["answerable"] for c in cases)
    print(f"\nanswered from the documents: {answered}/{n_ans} · documents claimed wrongly: {len(failed)} · "
          f"general-knowledge answers: {general} · model unavailable: {unavailable}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
