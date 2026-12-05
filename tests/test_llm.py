"""Generate step of the counter assistant (assistant/llm.py + validation in assistant/service.py).

A fake transport stands in for OpenRouter: no network, no key needed. Every failure
mode must fall back to the verbatim passages; only a clean, cited, non-verdict
summary is shown."""
import datetime as dt

import pytest

from assistant import llm, service
from assistant.models import AskRequest, KnownValues, PrepareRequest
from contracts.models import Citation, HistoryEntry, PatientFacts

QUESTION = "Warum wird die RSV-Impfung nicht vergütet?"
P = [
    Citation(doc_id="D05", page=1, quote="Für RSV-Impfungen für (nicht-schwangere) Erwachsene besteht aktuell "
             "keine Kostenübernahme durch die Grundversicherung."),
    Citation(doc_id="D05", page=11, quote="Hinweis: Per 2026 und bis auf weiteres nicht vergütet sind die "
             "RSV-Impfungen für nicht-schwangere Personen."),
]


class Fake:
    """Records every request; answers with `reply` (text), `status`, or raises `error`."""

    def __init__(self, reply="", status=200, error=None):
        self.reply, self.status, self.error, self.calls = reply, status, error, []

    def post(self, url, headers, body, timeout):
        self.calls.append({"url": url, "headers": headers, "body": body, "timeout": timeout})
        if self.error:
            raise self.error
        return self.status, {"model": body["model"], "choices": [{"message": {"content": self.reply}}]}


@pytest.fixture
def openrouter(monkeypatch):
    """ASSISTANT_LLM=openrouter with a fake transport; returns a function to set the reply."""
    monkeypatch.setenv("ASSISTANT_LLM", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-not-a-real-key")
    for var in ("OPENROUTER_BASE_URL", "OPENROUTER_MODEL", "OPENROUTER_PROVIDER"):
        monkeypatch.delenv(var, raising=False)
    holder = {}

    def use(**kw):
        holder["fake"] = Fake(**kw)
        monkeypatch.setattr(llm, "UrllibTransport", lambda: holder["fake"])
        return holder["fake"]
    return use


def ask(question=QUESTION, **prep_kw):
    prep = service.prepare(PrepareRequest(question=question, **prep_kw))
    return service.ask(AskRequest(outgoing_text=prep.outgoing_text, token=prep.token)), prep


GOOD = ("Laut BAG-Bulletin sind RSV-Impfungen für nicht-schwangere Erwachsene per 2026 bis auf weiteres "
        "nicht vergütet [P2]. Eine allfällige Kostenübernahme ist zurzeit in Prüfung [P1].")


# --- the exact payload -------------------------------------------------------------

def test_exact_payload():
    body = llm.payload(f"Question: {QUESTION}", P, "mistralai/mistral-large-2512", "mistral")
    assert body == {
        "model": "mistralai/mistral-large-2512",
        "messages": [
            {"role": "system", "content": llm.SYSTEM_PROMPT},
            {"role": "user", "content":
                "Question: Warum wird die RSV-Impfung nicht vergütet?\n\nPassages:\n"
                "[P1] D05, p. 1: Für RSV-Impfungen für (nicht-schwangere) Erwachsene besteht aktuell "
                "keine Kostenübernahme durch die Grundversicherung.\n"
                "[P2] D05, p. 11: Hinweis: Per 2026 und bis auf weiteres nicht vergütet sind die "
                "RSV-Impfungen für nicht-schwangere Personen."},
        ],
        "temperature": 0,
        "max_tokens": 300,
        "stream": False,
        "provider": {"zdr": True, "data_collection": "deny", "only": ["mistral"], "allow_fallbacks": False},
    }


def test_system_prompt_says_what_it_must():
    sp = llm.SYSTEM_PROMPT
    for phrase in ("only from the passages", "[P1]", "At most 3 sentences", "language of the question",
                   "should, may or can be vaccinated", "covered", "reply exactly NO_ANSWER"):
        assert phrase in sp


def test_only_the_question_line_leaves(openrouter):
    """Through prepare -> ask with a full session: only the scrubbed question and the public passages go out."""
    fake = openrouter(reply=GOOD)
    facts = PatientFacts(age=67, birth_date=dt.date(1959, 8, 2), sex="m", chronic_illness="yes", history=[
        HistoryEntry(vaccine="dtp", date=dt.date(2004, 9, 7), product="Td-pur", raw_text="Td-pur Lot 4402312C")])
    res, prep = ask("Herr Rochat, geb. 02.08.1959: warum wird die RSV-Impfung nicht vergütet?",
                    canton="NE", facts=facts, known=KnownValues(names=["Pierre-Alain Rochat"]))
    assert prep.outgoing_text == "Question: [NAME], geb. [DATE]: warum wird die RSV-Impfung nicht vergütet?"
    (call,) = fake.calls
    user = call["body"]["messages"][1]["content"]
    passages = "\n".join(f"[P{i}] {c.doc_id}, p. {c.page}: {c.quote}" for i, c in enumerate(res.citations, 1))
    assert user == f"{prep.outgoing_text}\n\nPassages:\n{passages}"
    for secret in ("Rochat", "1959", "4402312C", "2004", "Td-pur", "67", "65–69", "NE", "Context", "chronic"):
        assert secret not in user, secret
    assert set(call["body"]) == {"model", "messages", "temperature", "max_tokens", "stream", "provider"}
    assert call["url"] == "https://openrouter.ai/api/v1/chat/completions" and call["timeout"] <= 10


def test_every_request_asks_for_zero_data_retention(openrouter, monkeypatch):
    fake = openrouter(reply=GOOD)
    ask()
    monkeypatch.setenv("OPENROUTER_PROVIDER", "")         # unpinned still asks for ZDR
    monkeypatch.setenv("OPENROUTER_BASE_URL", "https://eu.openrouter.ai/api/v1")
    ask()
    assert len(fake.calls) == 2
    for call in fake.calls:
        assert call["body"]["provider"]["zdr"] is True
        assert call["body"]["provider"]["data_collection"] == "deny"
        assert call["body"]["temperature"] == 0 and call["body"]["stream"] is False
    assert fake.calls[1]["url"] == "https://eu.openrouter.ai/api/v1/chat/completions"
    assert "only" not in fake.calls[1]["body"]["provider"]


# --- what is shown -------------------------------------------------------------------

def test_good_summary_is_shown_with_its_model(openrouter):
    openrouter(reply=GOOD)
    res, _ = ask()
    assert res.summary == GOOD and res.model == "mistralai/mistral-large-2512"
    assert res.summary_note is None and res.answer.template == "assistant_answer_passages"


@pytest.mark.parametrize("reply", [
    "NO_ANSWER",
    "",
    "RSV-Impfungen sind nicht vergütet [P9].",                        # citation id that wasn't sent
    "RSV-Impfungen sind nicht vergütet [P1]. Das bleibt so.",          # a sentence without a citation
    "Ein Satz [P1]. Zwei [P1]. Drei [P2]. Vier [P2].",                 # more than 3 sentences
    "Sie dürfen den Patienten hier impfen [P1].",                      # permission
    "Die Krankenkasse bezahlt die Impfung nicht [P1].",                # coverage verdict
    "RSV wird von der Grundversicherung nicht übernommen [P1].",        # coverage wording (strict: dropped)
    "Die nächste Dosis ist im Oktober fällig [P2].",                   # schedule / due
    "Grippe und RSV können gleichzeitig verabreicht werden [P1].",      # co-administration
])
def test_doubtful_summaries_fall_back_to_passages(openrouter, reply):
    openrouter(reply=reply)
    res, _ = ask()
    assert res.summary is None and res.model == "none" and res.citations


@pytest.mark.parametrize("fake_kw", [
    {"error": TimeoutError("timed out")},
    {"error": OSError("connection refused")},
    {"status": 500},
    {"status": 401},
])
def test_failures_show_passages_and_summary_unavailable(openrouter, fake_kw):
    openrouter(**fake_kw)
    res, _ = ask()
    assert res.summary is None and res.citations
    assert res.summary_note.template == "assistant_summary_unavailable"


@pytest.mark.parametrize("url", [
    "https://api.openai.com/v1", "https://openrouter.ai.evil.example/api/v1",
    "http://openrouter.ai/api/v1", "https://evil.example/eu.openrouter.ai",
])
def test_other_hosts_are_refused_before_any_call(openrouter, monkeypatch, url):
    fake = openrouter(reply=GOOD)
    monkeypatch.setenv("OPENROUTER_BASE_URL", url)
    res, _ = ask()
    assert fake.calls == [] and res.summary is None
    assert res.summary_note.template == "assistant_summary_unavailable"


def test_missing_key_is_unavailable_and_nothing_is_sent(openrouter, monkeypatch):
    fake = openrouter(reply=GOOD)
    monkeypatch.delenv("OPENROUTER_API_KEY")
    res, _ = ask()
    assert fake.calls == [] and res.summary_note.template == "assistant_summary_unavailable"


def test_no_passage_no_call(openrouter):
    fake = openrouter(reply=GOOD)
    res, _ = ask("xyzzy quux blorf")
    assert fake.calls == [] and res.answer.template == "assistant_no_passage" and res.summary is None


def test_assistant_llm_none_is_unchanged(monkeypatch):
    monkeypatch.delenv("ASSISTANT_LLM", raising=False)
    monkeypatch.setattr(llm, "UrllibTransport", lambda: pytest.fail("no model may be called"))
    res, _ = ask()
    assert res.summary is None and res.model == "none" and res.summary_note is None
    assert res.answer.template == "assistant_answer_passages" and res.citations


def test_the_key_never_appears_in_the_body(openrouter):
    fake = openrouter(reply=GOOD)
    ask()
    assert "sk-or-test" not in str(fake.calls[0]["body"])
    assert fake.calls[0]["headers"]["Authorization"] == "Bearer sk-or-test-not-a-real-key"


# --- sentence splitting keeps abbreviations together ------------------------------------

def test_sentence_split():
    assert service.sentences("Gemäss Art. 12a KLV, z. B. ab 75 Jahren [P1]. Zweiter Satz. [P2]") == [
        "Gemäss Art. 12a KLV, z. B. ab 75 Jahren [P1].", "Zweiter Satz [P2]."]


def test_llm_code_logs_nothing():
    """No logging or printing in the generate step: the key, questions and answers stay out of logs."""
    import re
    from pathlib import Path
    src = Path(llm.__file__).read_text()
    for banned in (r"import logging", r"\bprint\(", r"(?<![\w.])open\(", r"write_text\("):
        assert not re.search(banned, src), banned


def test_summary_templates_in_every_language():
    import json
    from pathlib import Path
    i18n = Path(__file__).resolve().parents[1] / "web" / "src" / "i18n"
    for lang in ("de", "fr", "en", "it"):
        keys = json.loads((i18n / f"{lang}.json").read_text())
        for tid in ("assistant_ai_summary", "assistant_summary_unavailable", "assistant_go_to_passage"):
            assert tid in keys, f"{lang}: {tid}"
