"""Generate step of the counter assistant (assistant/llm.py + validation in assistant/service.py).

A fake transport stands in for OpenRouter: no network, no key needed. Every failure
mode must fall back to the verbatim passages; only a clean, cited, non-verdict
summary is shown."""
import copy
import datetime as dt
import time

import pytest

from assistant.route import vaccines_in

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


class Clock:
    """A fake monotonic clock: each model call 'takes' `per_call` seconds."""

    def __init__(self, per_call):
        self.now, self.per_call = 0.0, per_call

    def __call__(self):
        return self.now


class Fake:
    """Records every request (a deep copy of the body). Answers with `reply` (text, or a list:
    one per call, the last repeats), `status`, or raises `error` (from call `fail_at`, 1-based)."""

    def __init__(self, reply="", status=200, error=None, fail_at=1, clock=None, sleep=0.0):
        self.replies = reply if isinstance(reply, list) else [reply]
        self.status, self.error, self.fail_at, self.calls = status, error, fail_at, []
        self.clock, self.sleep = clock, sleep

    def post(self, url, headers, body, timeout):
        if self.clock:
            self.clock.now += self.clock.per_call
        if self.sleep:
            time.sleep(self.sleep)
        self.calls.append({"url": url, "headers": headers, "body": copy.deepcopy(body), "timeout": timeout})
        n = len(self.calls)
        if self.error and n >= self.fail_at:
            raise self.error
        text = self.replies[min(n, len(self.replies)) - 1]
        return self.status, {"model": body["model"], "choices": [{"message": {"content": text}}]}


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


# Cites the real passages BM25 finds for QUESTION: [P2] = D02 p.21, [P1] = D05 p.11.
GOOD = ("Für erwachsene Personen gibt es keine Kostenübernahme der RSV-Impfung, ausser für schwangere "
        "Personen [P2]. Per 2026 und bis auf weiteres sind die RSV-Impfungen nicht vergütet [P1].")


# --- the exact payload -------------------------------------------------------------

def test_exact_payload():
    body = llm.payload(f"Question: {QUESTION}", P, "mistralai/mistral-small-2603", "mistral")
    assert body == {
        "model": "mistralai/mistral-small-2603",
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
        "max_tokens": 200,
        "stream": False,
        "provider": {"zdr": True, "data_collection": "deny", "only": ["mistral"], "allow_fallbacks": False},
    }


def test_system_prompt_says_what_it_must():
    sp = llm.SYSTEM_PROMPT
    for phrase in ("answer from them only", "Never add a sentence the passages do not say", "GENERAL: <answer>", "[P1]", "At most 3 sentences", "in German", "Never add a translation",
                   "should, may or can be vaccinated", "covered", "reply exactly NO_ANSWER",
                   "SEARCH: <search terms>", "German search terms", "3 turns in all"):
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
    found = service._passages(service._query(prep.outgoing_text.removeprefix("Question: ")), service.FIRST_K)
    passages = "\n".join(f"[P{i}] {c.doc_id}, p. {c.page}: {c.quote}" for i, c in enumerate(found, 1))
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

def test_good_summary_is_shown_with_exactly_its_sources(openrouter):
    """GOOD cites [P2] then [P1]: shown with those two passages, renumbered in order of use."""
    fake = openrouter(reply=GOOD)
    res, _ = ask()
    sent = service._passages(service._query(QUESTION), service.FIRST_K)
    assert len(fake.calls) == 1 and len(sent) == service.FIRST_K
    assert res.summary == GOOD.replace("[P1]", "[PX]").replace("[P2]", "[P1]").replace("[PX]", "[P2]")
    assert (sent[1].doc_id, sent[1].page, sent[0].doc_id, sent[0].page) == ("P09", 40, "D05", 11)  # P09: RSV guideline, "7.2 Vergütung"
    assert res.citations == [sent[1], sent[0]]
    assert res.model == "mistralai/mistral-small-2603" and res.answer.params == {"n": 2}
    assert res.summary_note is None and res.answer.template == "assistant_answer_passages"


@pytest.mark.parametrize("reply", [
    "NO_ANSWER",
    "",
    "RSV-Impfungen sind nicht vergütet [P9].",                        # citation id that wasn't sent
    "Ein Satz [P1]. Zwei [P1]. Drei [P2]. Vier [P2].",                 # more than 3 sentences
    "Sie dürfen den Patienten hier impfen [P1].",                      # permission
    "Die Krankenkasse bezahlt die Impfung nicht [P1].",                # coverage verdict
    "RSV wird von der Grundversicherung nicht übernommen [P1].",        # coverage wording (strict: dropped)
    "Die nächste Dosis ist im Oktober fällig [P2].",                   # schedule / due
    "Grippe und RSV können gleichzeitig verabreicht werden [P1].",      # co-administration
    # grounding: cites a real passage but says something it doesn't
    "RSV-Impfungen sind per 2027 nicht vergütet [P1].",                # a number not in the passage
    "Drei Dosen der RSV-Impfung sind nötig [P1].",                     # a number word not in the passage
    "Die Impfung schützt sehr zuverlässig vor schweren Verläufen und Spitalaufenthalten [P1].",  # content not there
    "Les vaccins à ARNm contiennent les instructions pour produire une protéine virale [P1].",  # not German: not checkable
])
def test_doubtful_summaries_fall_back_to_passages(openrouter, reply):
    openrouter(reply=reply)
    res, _ = ask()
    assert res.summary is None and res.model == "none" and res.citations


@pytest.mark.parametrize("reply", [
    "RSV-Impfungen sind nicht vergütet [P1]. Das bleibt so.",          # a sentence without a citation
    "Per 2026 und bis auf weiteres sind die RSV-Impfungen nicht vergütet [P1]. "
    "RSV vaccinations are not reimbursed [P1].",                         # an added English sentence
    "Per 2026 und bis auf weiteres sind die RSV-Impfungen nicht vergütet [P1]. "
    "Die Impfung schützt sehr zuverlässig vor Spitalaufenthalten [P1].",  # an added unsupported claim
])
def test_unsupported_sentences_are_dropped_checked_ones_kept(openrouter, reply):
    openrouter(reply=reply)
    res, _ = ask()
    first = service.sentences(reply)[0]
    assert res.summary == first and res.summary_source == "documents"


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


CHECKED_DE = "Per 2026 und bis auf weiteres sind die RSV-Impfungen nicht vergütet [P1]."
FR = "En 2026 et jusqu'à nouvel ordre, les vaccins VRS ne sont pas remboursés [P1]."


def test_translation_of_the_checked_german_answer_is_shown(openrouter, monkeypatch):
    """Call 1: the question in German. Call 2: the German answer, checked against the passages.
    Call 3: its translation, which receives only that German text, and is shown because it
    matches sentence by sentence."""
    monkeypatch.setattr(service, "question_language", lambda q: "fr")
    fake = openrouter(reply=[QUESTION, CHECKED_DE, FR])
    res, _ = ask()
    assert res.summary == FR and res.summary_note is None
    third = fake.calls[2]["body"]["messages"]
    assert third == [{"role": "system", "content": llm.TRANSLATE_PROMPT.format(language="French")},
                     {"role": "user", "content": CHECKED_DE}]
    assert fake.calls[2]["body"]["provider"]["zdr"] is True


@pytest.mark.parametrize("translation", [
    "Les vaccins VRS ne sont pas remboursés depuis 2025 [P1].",                 # other number
    "Les vaccins VRS ne sont pas remboursés en 2026 [P2].",                     # other citation
    "Non remboursés en 2026 [P1]. Ils sont très efficaces [P1].",              # extra sentence
    "En 2026, vous pouvez vacciner ce patient en pharmacie [P1].",             # rule wording
    "",                                                                        # failed call
])
def test_mismatching_translation_shows_the_checked_german(openrouter, monkeypatch, translation):
    monkeypatch.setattr(service, "question_language", lambda q: "fr")
    openrouter(reply=[QUESTION, CHECKED_DE, translation])
    res, _ = ask()
    assert res.summary == CHECKED_DE and res.summary_note.template == "assistant_summary_in_german"


@pytest.mark.parametrize("q,lang", [
    ("Warum wird die RSV-Impfung nicht vergütet?", "de"),
    ("Pourquoi la vaccination contre le VRS n'est-elle pas remboursée ?", "fr"),
    ("Why is the RSV vaccination not reimbursed?", "en"),
    ("Perché la vaccinazione non è rimborsata?", "it"),
    ("RSV?", "de"),
])
def test_question_language(q, lang):
    assert service.question_language(q) == lang


@pytest.mark.parametrize("text,reason", [
    ("NO_ANSWER", "no_answer"),
    ("Text ohne Zitat.", "uncited"),
    ("Per 2027 sind RSV-Impfungen nicht vergütet [P1].", "ungrounded"),
])
def test_check_summary_says_why(text, reason):
    passages = service._passages(service._query(QUESTION), service.FIRST_K)
    assert service.check_summary(text, passages) == (None, reason)


# --- three rounds of searching ---------------------------------------------------------

def test_search_round_sends_only_new_passages_numbered_on(openrouter):
    nxt = service.FIRST_K + 1   # first passage of the search, numbered on
    fake = openrouter(reply=["SEARCH: RSV Schutzwirkung Jahre",
                             f"Die Evidenz deutet auf eine Schutzwirkung der RSV-Impfungen über mindestens 3 Jahre hin [P{nxt}]."])
    res, _ = ask()
    first = service._passages(service._query(QUESTION), service.FIRST_K)
    found = service._passages("RSV Schutzwirkung Jahre", service.SEARCH_K)
    new = [c for c in found if c not in first]
    assert new and len(fake.calls) == 2
    second = fake.calls[1]["body"]
    assert second["messages"][:2] == fake.calls[0]["body"]["messages"]
    assert second["messages"][2:] == [
        {"role": "assistant", "content": "SEARCH: RSV Schutzwirkung Jahre"},
        {"role": "user", "content": "Passages:\n" + "\n".join(
            f"[P{i}] {c.doc_id}, p. {c.page}: {c.quote}" for i, c in enumerate(new, nxt))},
    ]
    assert second["provider"]["zdr"] is True
    # the answer cites [P6]: shown with that one passage, as [P1]
    assert res.summary == ("Die Evidenz deutet auf eine Schutzwirkung der RSV-Impfungen über mindestens "
                           "3 Jahre hin [P1].") and res.citations == [new[0]]


def test_at_most_three_rounds(openrouter):
    fake = openrouter(reply="SEARCH: RSV Kostenübernahme")
    res, _ = ask()
    assert len(fake.calls) == llm.MAX_ROUNDS == 3
    assert fake.calls[2]["body"]["messages"][-1]["content"].endswith(
        "No more searches: answer from the passages, or with GENERAL: (rule 7), or reply NO_ANSWER.")
    # No answer after three rounds: the passages, and a written "I can't say it reliably".
    assert res.summary is None and res.citations
    assert res.summary_note.template == "assistant_no_answer_written"


def test_no_passage_at_first_the_model_may_search(openrouter):
    # The answer must be supported by the passage found (D05 p.11): it is checked, like any other.
    fake = openrouter(reply=["SEARCH: RSV Impfung nicht vergütet",
                             "Per 2026 und bis auf weiteres sind die RSV-Impfungen für nicht-schwangere Personen nicht vergütet [P1]."])
    res, _ = ask("xyzzy quux blorf")
    assert fake.calls[0]["body"]["messages"][1]["content"] == (
        "Question: xyzzy quux blorf\n\nPassages:\n(none found)")
    assert res.summary == "Per 2026 und bis auf weiteres sind die RSV-Impfungen für nicht-schwangere Personen nicht vergütet [P1]."
    assert len(res.citations) == 1


def test_nothing_found_in_three_rounds_is_i_dont_know(openrouter):
    fake = openrouter(reply=["SEARCH: xyzzy", "SEARCH: quux", "NO_ANSWER"])
    res, _ = ask("xyzzy quux blorf")
    assert len(fake.calls) == 3 and fake.calls[1]["body"]["messages"][-1]["content"] == "No new passages found."
    assert res.answer.template == "assistant_no_passage" and res.summary is None and res.citations == []


def test_failure_in_a_later_round_keeps_the_passages(openrouter):
    openrouter(reply="SEARCH: Herpes zoster", error=TimeoutError("timed out"), fail_at=2)
    res, _ = ask()
    assert res.summary is None and res.citations
    assert res.summary_note.template == "assistant_summary_unavailable"


def test_search_terms_are_one_line_only():
    assert llm.search_terms("SEARCH: RSV Vergütung") == "RSV Vergütung"
    assert llm.search_terms("SEARCH: a\nb") is None and llm.search_terms("Antwort [P1].") is None
    assert len(llm.search_terms("SEARCH: " + "x" * 500)) == llm.MAX_QUERY


def test_no_model_no_passage_is_i_dont_know(monkeypatch):
    monkeypatch.delenv("ASSISTANT_LLM", raising=False)
    monkeypatch.setattr(llm, "UrllibTransport", lambda: pytest.fail("no model may be called"))
    res, _ = ask("xyzzy quux blorf")
    assert res.answer.template == "assistant_no_passage" and res.summary is None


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


# --- the 30-second limit ---------------------------------------------------------------

@pytest.mark.parametrize("per_call, calls", [(7.0, 3), (8.0, 2)])
def test_rounds_share_one_budget(openrouter, per_call, calls):
    """7 s per call: round 3 still starts, capped at the 4 s left of 18. 8 s per call: only 2 s
    would be left, so round 3 is not started. Either way the timeouts add up to <= BUDGET_S."""
    clock = Clock(per_call=per_call)
    fake = openrouter(reply="SEARCH: RSV Kostenübernahme", clock=clock)
    cites = service._passages("RSV Kostenübernahme", 3)
    res = llm.research("Question: RSV?", cites, lambda q: [], transport=fake, clock=clock)
    assert len(fake.calls) == calls and res.passages == cites and res.text is None
    starts = [0.0] + [per_call * i for i in range(1, calls)]
    for start, call in zip(starts, fake.calls):
        assert call["timeout"] == pytest.approx(min(llm.TIMEOUT_S, llm.BUDGET_S - start))
        assert start + call["timeout"] <= llm.BUDGET_S
    assert res.failed == (calls < llm.MAX_ROUNDS)


def test_a_hanging_call_is_cut_off(openrouter, monkeypatch):
    """A response slower than the timeout is abandoned at the timeout, whatever the socket does."""
    monkeypatch.setattr(llm, "TIMEOUT_S", 0.2)
    fake = openrouter(reply=GOOD, sleep=1.0)
    t0 = time.monotonic()
    res, _ = ask()
    assert time.monotonic() - t0 < 0.9
    assert res.summary is None and res.citations and res.summary_note.template == "assistant_summary_unavailable"


def test_question_to_answer_fits_in_30_seconds():
    """Worst case: prepare's local rewrite times out, then every model round runs to the budget."""
    from assistant import rewrite
    assert rewrite.TIMEOUT_S + llm.BUDGET_S <= 26  # 4 s left for search, scrubbing, network, UI
    assert llm.TIMEOUT_S <= llm.BUDGET_S


def test_a_hanging_local_rewrite_is_cut_off(monkeypatch):
    """Layer 3 (prepare) has the same hard cut-off: a stalled Ollama can't eat the 30 s."""
    from assistant import rewrite
    monkeypatch.setattr(rewrite, "TIMEOUT_S", 0.2)
    monkeypatch.setattr(rewrite, "_post", lambda url, body, timeout: time.sleep(1.0) or {"response": "x"})
    t0 = time.monotonic()
    with pytest.raises(rewrite.RewriterUnavailable):
        rewrite.OllamaRewriter().rewrite("Wie lange schützt die Impfung?")
    assert time.monotonic() - t0 < 0.9


# --- GENERAL: the documents had no answer -> the model's general knowledge, labelled -----

def test_general_answer_is_shown_labelled_without_sources(openrouter):
    openrouter(reply="GENERAL: Ein mRNA-Impfstoff enthält eine Bauanleitung für ein Virusprotein. "
                     "Die Körperzellen bilden dieses Protein, und das Immunsystem lernt es zu erkennen.")
    out, _ = ask("Wie funktioniert ein mRNA-Impfstoff im Körper?")
    assert out.summary_source == "general" and out.answer.template == "assistant_answer_general"
    assert out.summary.startswith("Ein mRNA-Impfstoff")
    # scored against the best passage found (shown for checking): low, as nothing backs it
    assert len(out.parts) == 2 and out.score == min(p.score for p in out.parts) and out.score < 60


def test_general_label_with_citations_is_checked_as_a_documents_answer(openrouter):
    openrouter(reply="GENERAL: " + GOOD)
    res, _ = ask()
    assert res.summary_source == "documents" and res.summary and len(res.citations) == 2


@pytest.mark.parametrize("reply, reason", [
    ("GENERAL: Laut Impfplan gilt das so [P1].", "cited"),                    # sources it was not given
    ("GENERAL: Die Grippeimpfung wird von der Krankenkasse bezahlt.", "rule_like"),
    ("GENERAL: NO_ANSWER", "no_answer"),
    ("GENERAL: Die Impfung umfasst zwei Dosen, etwa mit Shingrix.", "brand"),     # never brands
    ("GENERAL: Der Impfstoff Arexvy® wird einmal gegeben.", "brand"),
    ("GENERAL: " + "Ein Satz. " * 5, "too_long"),
])
def test_general_answer_is_checked(openrouter, reply, reason):
    assert service.check_general(reply.removeprefix("GENERAL:"))[1] == reason
    openrouter(reply=reply)
    out, _ = ask("Wie funktioniert ein mRNA-Impfstoff im Körper?")
    assert out.summary is None


def test_sentence_citing_a_passage_about_another_vaccine_is_dropped():
    zoster = Citation(doc_id="D01", page=15, quote="Herpes Zoster: 2 Dosen im Abstand von 2 Monaten.")
    covid = Citation(doc_id="D01", page=30, quote="Covid-19: Minimalabstand von 6 Monaten zur letzten Impfung.")
    text = "Der Abstand beträgt 2 Monate [P1]. Der Minimalabstand beträgt 6 Monate [P2]."
    assert service.on_topic(text, [zoster, covid], vaccines_in("Abstand Covid Impfung?")) == \
        "Der Minimalabstand beträgt 6 Monate [P2]."
    assert service.on_topic("Der Abstand beträgt 2 Monate [P1].", [zoster], vaccines_in("Covid?")) is None
    assert service.on_topic("Text [P1].", [zoster], []) == "Text [P1]."   # no vaccine named: unchanged


def test_only_question_and_earlier_question_lines_may_leave():
    ok = "Question: und Covid?\nEarlier question: Darf ich Grippe impfen?"
    assert llm.question_line(ok) == ok
    with pytest.raises(llm.LLMUnavailable):
        llm.question_line("Question: x\nContext: age 67, NE")   # any other line: refused


# --- an uncited answer about what the passages say gets their source, else no answer ---

def test_uncited_answer_the_passages_support_is_shown_with_its_source(openrouter):
    # GOOD without its citations, labelled GENERAL: the passages support it, so it is sourced.
    openrouter(reply="GENERAL: " + service.CITE.sub("", GOOD).replace(" .", "."))
    res, _ = ask()
    assert res.summary_source == "documents" and res.summary and res.citations
    assert all(service.CITE.search(x) for x in service.sentences(res.summary))


def test_unsourced_answer_about_a_vaccine_is_not_shown(openrouter):
    """General knowledge about one of the eight vaccines may contradict the documents
    ("Covid: mindestens 4 Wochen" vs. 6 months): "I don't know" and the passages instead."""
    openrouter(reply="GENERAL: Bei der RSV-Impfung treten oft leichte Kopfschmerzen auf.")
    res, _ = ask()
    assert res.summary is None and res.summary_note.template == "assistant_no_sourced_answer"
    assert res.citations       # the passages found, for checking


def test_unsourced_answer_without_a_vaccine_is_labelled_with_its_low_score(openrouter):
    openrouter(reply="GENERAL: Ein Totimpfstoff enthält abgetötete Erreger oder deren Bestandteile.")
    res, _ = ask("Wie funktioniert ein Totimpfstoff?")
    assert res.summary_source == "general" and res.score is not None


def test_documents_answer_is_scored_per_sentence(openrouter):
    openrouter(reply=GOOD)
    res, _ = ask()
    assert [p.text for p in res.parts] == service.sentences(res.summary)
    assert all(p.score >= 60 for p in res.parts) and res.score == min(p.score for p in res.parts)


def test_support_counts_words_and_numbers():
    c = [Citation(doc_id="D01", page=30, quote="Minimalabstand von 6 Monaten zur letzten Impfung.")]
    assert service.support("Minimalabstand von 6 Monaten zur letzten Impfung [P1].", c) == 100
    assert service.support("Minimalabstand von 2 Monaten [P1].", c) < 100      # the number is not there
    assert service.support("Irgendwas völlig anderes.", []) == 0


def test_off_topic_sources_are_removed_from_a_sentence():
    covid = Citation(doc_id="D01", page=30, quote="Covid-19: Minimalabstand von 6 Monaten zur letzten Impfung.")
    pcv = Citation(doc_id="D01", page=12, quote="Pneumokokken: Minimalabstand 6 Monate zwischen Dosis 2 und 3.")
    text = "Der Minimalabstand beträgt 6 Monate [P1][P2]."
    assert service.on_topic(text, [covid, pcv], vaccines_in("Covid Abstand?")) == "Der Minimalabstand beträgt 6 Monate [P1]."


def test_bracketed_notes_are_removed_from_a_general_answer():
    text, reason = service.check_general("Die Impfung regt das Immunsystem an [allgemein bekanntes Wissen].")
    assert reason == "ok" and text == "Die Impfung regt das Immunsystem an."


# --- patterns from the live catalogue run (tests/assistant_eval.yaml) ------------------------

ANTICOAG = Citation(doc_id="D01", page=43, quote=(
    "Bei Antikoagulation oder Blutungsneigung wird intramuskulär mit einer feinen Nadel geimpft. "
    "Danach wird die Einstichstelle während mindestens zwei Minuten komprimiert, ohne Reiben. "
    "Nicht aspirieren, Aspirieren würde bei Blutungsneigung zu mehr lokalen Reaktionen führen. "
    "Die Krankenkasse bezahlt die Impfung."))


def test_long_answer_keeps_its_first_three_checked_sentences():
    text = ("Bei Antikoagulation wird intramuskulär mit einer feinen Nadel geimpft [P1]. "
            "Die Einstichstelle wird mindestens zwei Minuten komprimiert [P1]. "
            "Nicht aspirieren bei Blutungsneigung [P1]. "
            "Komprimiert wird ohne Reiben [P1].")
    out, reason = service.check_summary(text, [ANTICOAG])
    assert reason == "ok_partial" and len(service.sentences(out)) == service.MAX_SENTENCES
    assert out == " ".join(service.sentences(text)[:3])


def test_rule_wording_drops_only_its_own_sentence():
    text = ("Bei Antikoagulation wird intramuskulär mit einer feinen Nadel geimpft [P1]. "
            "Die Krankenkasse bezahlt die Impfung [P1].")
    assert service.check_summary(text, [ANTICOAG]) == (
        "Bei Antikoagulation wird intramuskulär mit einer feinen Nadel geimpft [P1].", "ok_partial")
    assert service.check_summary("Die Krankenkasse bezahlt die Impfung [P1].", [ANTICOAG]) == (None, "rule_like")


def test_a_sentence_with_nothing_checkable_is_not_grounded():
    assert not service.grounded("Ein Satz [P1].", [ANTICOAG])
    assert service.grounded("Zwei Minuten [P1].", [ANTICOAG])


def test_a_leading_citation_moves_out_of_the_sentence():
    out, _ = service.check_summary("[P1] Bei Antikoagulation wird mit einer feinen Nadel geimpft [P1].", [ANTICOAG])
    assert out == "Bei Antikoagulation wird mit einer feinen Nadel geimpft [P1]."


@pytest.mark.parametrize("question, lang", [
    ("Da che età è raccomandata la vaccinazione contro lo pneumococco?", "it"),
    ("Quanto dura la protezione del vaccino antinfluenzale?", "it"),
    ("Qui doit se faire vacciner contre la grippe ?", "fr"),
    ("How many doses of the TBE vaccine are needed?", "en"),
    ("Wie viele Dosen RSV-Impfung braucht ein Erwachsener?", "de"),
])
def test_question_language(question, lang):
    assert service.question_language(question) == lang


RSV_MAB_P = Citation(doc_id="D05", page=5, quote=(
    "Gegen RSV wird allen Säuglingen im ersten Lebensjahr eine Dosis eines langwirksamen monoklonalen Antikörpers (mAB) empfohlen."))
RSV_ADULT_P = Citation(doc_id="D05", page=7, quote=(
    "Die RSV-Impfung wird allen Erwachsenen ab 75 Jahren als einmalige Dosis empfohlen."))


def test_rsv_vaccination_answer_drops_the_infants_antibodies():
    text = ("Die RSV-Impfung wird allen Erwachsenen ab 75 Jahren empfohlen [P2]. "
            "Allen Säuglingen wird eine Dosis eines monoklonalen Antikörpers empfohlen [P1].")
    vs = vaccines_in("Für wen wird die RSV-Impfung empfohlen?")
    assert service.on_topic(text, [RSV_MAB_P, RSV_ADULT_P], vs, "Für wen wird die RSV-Impfung empfohlen?") == \
        "Die RSV-Impfung wird allen Erwachsenen ab 75 Jahren empfohlen [P2]."
    # a question about infants or antibodies keeps them
    q = "Welche Antikörper bekommen Säuglinge gegen RSV?"
    assert service.on_topic(text, [RSV_MAB_P, RSV_ADULT_P], vaccines_in(q), q) == text


@pytest.mark.parametrize("question, emergency", [
    ("Was tun bei einer anaphylaktischen Reaktion nach der Impfung?", True),
    ("Wie verhalte ich mich, wenn jemand nach der Impfung ohnmächtig wird?", True),
    ("Que faire en cas de malaise après la vaccination ?", True),
    ("What should I do if someone faints after the vaccine?", True),
    ("Was ist eine Kontraindikation für eine Impfung?", False),
    ("Wann muss eine Impfung wegen akuter Krankheit verschoben werden?", False),
])
def test_emergency_questions_are_recognised(question, emergency):
    assert bool(service.EMERGENCY.search(service.fold(question))) == emergency


def test_emergency_question_gets_passages_and_a_note_never_a_model_summary(openrouter):
    fake = openrouter(reply="Bei einer anaphylaktischen Reaktion ist die Impfung zu verschieben [P1].")
    out, _ = ask("Was tun bei einer anaphylaktischen Reaktion nach der Impfung?")
    assert out.summary is None and out.summary_note.template == "assistant_emergency"
    assert not fake.calls


def test_a_sentence_fragment_is_not_shown():
    assert service.check_summary("deltoideus) und Kompression für mindestens zwei Minuten [P1].", [ANTICOAG])[0] is None
    assert service.sentences("Im M. deltoideus impfen [P1]. Danach komprimieren [P1].")[0] == "Im M. deltoideus impfen [P1]."


def test_rsv_vaccination_answer_does_not_stand_on_an_antibody_passage():
    text = "Die RSV-Impfung wird für Säuglinge im ersten Lebensjahr empfohlen [P1]."
    q = "Ab welchem Alter wird die RSV-Impfung empfohlen?"
    assert service.on_topic(text, [RSV_MAB_P], vaccines_in(q), q) is None


def test_a_number_must_stand_in_a_source_sentence_about_the_same_thing():
    fsme = Citation(doc_id="D02", page=14, quote=(
        "Die Impfung wird ab 5 Jahren in Risikogebieten empfohlen. FSME: danach Auffrischimpfung alle 10 Jahre."))
    assert service.grounded("Die FSME-Auffrischimpfung erfolgt alle 10 Jahre [P1].", [fsme])
    assert not service.grounded("Die FSME-Auffrischimpfung erfolgt alle 5 Jahre [P1].", [fsme])


def test_rsv_vaccination_answer_drops_sentences_about_infants_only():
    adult = Citation(doc_id="D05", page=7, quote=(
        "Die RSV-Impfung wird für Säuglinge ab dem ersten Lebensmonat und für Schwangere empfohlen."))
    q = "Ab welchem Alter wird die RSV-Impfung empfohlen?"
    text = "Die RSV-Impfung wird für Säuglinge ab dem ersten Lebensmonat empfohlen [P1]."
    assert service.on_topic(text, [adult], vaccines_in(q), q) is None
    text = "Die RSV-Impfung wird für Schwangere empfohlen [P1]."
    assert service.on_topic(text, [adult], vaccines_in(q), q) == text


@pytest.mark.parametrize("text, shown", [
    ("2 Dosen des adjuvantierten Subunit-Impfstoffs (Shingrix®) im Abstand von 2 Monaten [P1].",
     "2 Dosen des adjuvantierten Subunit-Impfstoffs im Abstand von 2 Monaten [P1]."),
    ("1 Einzeldosis des RSV-Impfstoffs Abrysvo® zwischen der 32+0 und 36+0 SSW [P1].",
     "1 Einzeldosis des RSV-Impfstoffs zwischen der 32+0 und 36+0 SSW [P1]."),
    ("Abrysvo® soll allen Schwangeren angeboten werden [P1].", "Der Impfstoff soll allen Schwangeren angeboten werden [P1]."),
    ("Empfohlen ist Comirnaty oder Spikevax [P1]. Die Impfung erfolgt jährlich [P1].", "Die Impfung erfolgt jährlich [P1]."),
    ("Empfohlen ist Comirnaty oder Spikevax [P1].", None),
    ("Die Grippeimpfung wird empfohlen [P1].", "Die Grippeimpfung wird empfohlen [P1]."),
])
def test_documents_answer_names_no_product(text, shown):
    assert service.without_brands(text) == shown


def test_rsv_pregnancy_sentence_naming_the_antibodies_stays():
    p = Citation(doc_id="D05", page=4, quote=(
        "Der RSV-Impfstoff soll allen Schwangeren zwischen der 32+0 und 36+0 SSW angeboten werden, "
        "sofern nicht vorgesehen ist, dass das Neugeborene mAB erhalten wird."))
    q = "Wann soll eine Schwangere gegen RSV geimpft werden?"
    text = ("Der RSV-Impfstoff soll allen Schwangeren zwischen der 32+0 und 36+0 SSW angeboten werden, "
            "sofern das Neugeborene keine mAB erhält [P1].")
    assert service.on_topic(text, [p], vaccines_in(q), q) == text


FR_QUESTION = "Pourquoi la vaccination contre le VRS n'est-elle pas remboursée ?"


def test_a_french_question_takes_the_german_path(openrouter):
    """Call 1 gets only the (scrubbed) French question and returns it in German; the answer is
    then searched and asked in German, exactly as for a German question, and translated back."""
    fake = openrouter(reply=[QUESTION, CHECKED_DE, FR])
    res, _ = ask(FR_QUESTION)
    assert fake.calls[0]["body"]["messages"] == [
        {"role": "system", "content": llm.TO_GERMAN_PROMPT}, {"role": "user", "content": FR_QUESTION}]
    assert fake.calls[1]["body"]["messages"][1]["content"].startswith(service.QUESTION + QUESTION)
    assert res.summary == FR


@pytest.mark.parametrize("reply", [
    "",                                                     # failed call
    "Warum wird [NAME] die RSV-Impfung nicht vergütet?",    # a placeholder added
    "Question: Warum?",                                     # a protocol line
    "x" * 500,                                              # too long
])
def test_a_doubtful_question_translation_keeps_the_question_as_asked(openrouter, reply):
    openrouter(reply=[reply])
    assert service._in_german(FR_QUESTION) == FR_QUESTION


def test_a_german_question_is_not_translated(openrouter):
    fake = openrouter(reply=[CHECKED_DE])
    assert service._in_german(QUESTION) == QUESTION and not fake.calls


# --- one time budget for the whole question (translations included) ---------------

class FullTimeFake(Fake):
    """Every model call takes its whole timeout on the fake clock: the worst case."""

    def post(self, url, headers, body, timeout):
        self.clock.now += timeout
        return super().post(url, headers, body, timeout)


@pytest.mark.parametrize("replies", [
    [QUESTION, "SEARCH: RSV Vergütung"],   # keeps searching until the budget is spent
    [QUESTION, CHECKED_DE, FR],            # answers, then the translation back
])
def test_a_french_question_fits_the_budget_in_the_worst_case(openrouter, monkeypatch, replies):
    """Question into German, every round and the answer back: all within BUDGET_S, so with
    prepare's rewrite the question still gets its answer within 30 s."""
    clock = Clock(per_call=0.0)
    fake = FullTimeFake(reply=replies, clock=clock)
    monkeypatch.setattr(llm, "UrllibTransport", lambda: fake)
    monkeypatch.setattr(llm, "now", clock)
    res, _ = ask(FR_QUESTION)
    assert clock.now <= llm.BUDGET_S
    assert fake.calls[0]["timeout"] == llm.TO_GERMAN_MAX_S
    assert all(c["timeout"] >= llm.MIN_CALL_S for c in fake.calls)
    assert res.citations  # whatever ran out, the passages are shown


def test_the_answer_back_keeps_its_reserve(openrouter, monkeypatch):
    """The rounds stop BACK_RESERVE_S early for a French question, so the checked German answer
    can still be translated; a German question may use the whole budget for its rounds."""
    clock = Clock(per_call=0.0)
    fake = FullTimeFake(reply=[QUESTION, CHECKED_DE, FR], clock=clock)
    monkeypatch.setattr(llm, "UrllibTransport", lambda: fake)
    monkeypatch.setattr(llm, "now", clock)
    res, _ = ask(FR_QUESTION)
    assert fake.calls[-1]["timeout"] >= llm.BACK_RESERVE_S
    assert res.summary == FR


def test_no_time_left_means_no_translation_call(openrouter):
    fake = openrouter(reply=["anything"])
    assert llm.to_german(FR_QUESTION, timeout=llm.MIN_CALL_S - 0.1) is None
    assert llm.translate(CHECKED_DE, "fr", timeout=0.0) is None
    assert not fake.calls


# --- every question gets a written sentence (tests/assistant_pharmacist_questions.yaml) ----

def _pharmacist_questions():
    import yaml
    from pathlib import Path
    return yaml.safe_load((Path(__file__).parent / "assistant_pharmacist_questions.yaml").read_text())["questions"]


@pytest.mark.parametrize("reply", ["NO_ANSWER", "[P1]", "SEARCH: Impfung", "Zudem gilt das [P1].",
                                   "GENERAL: Shingrix® ist für alle gut."])
def test_every_pharmacist_question_gets_a_written_answer(openrouter, reply):
    # Whatever the model replies (nothing, a bare citation, endless searching, a fragment, a brand),
    # the pharmacist reads a sentence: the rules' message, a checked answer, or a fixed note.
    openrouter(reply=reply)
    for q in _pharmacist_questions():
        prep = service.prepare(PrepareRequest(question=q, canton="VD"))
        if prep.route == "rules":
            assert prep.message.template, q
            continue
        res = service.ask(AskRequest(outgoing_text=prep.outgoing_text, token=prep.token))
        assert res.summary or res.summary_note or res.answer.template == "assistant_needs_context", q


@pytest.mark.parametrize("q", ["Welche offizielle Quelle belegt diese Impfempfehlung?",
                               "Von welchem Datum ist die verwendete Empfehlung?",
                               "Welcher Abstand ist nach einer Immunglobulingabe vor diesem Impfstoff erforderlich?"])
def test_a_question_pointing_at_nothing_asks_back_and_sends_nothing(openrouter, q):
    fake = openrouter(reply=GOOD)
    res, _ = ask(q, canton="VD")
    # Asked about "dieser Impfung", the model had answered about Mpox: no call at all.
    assert not fake.calls and res.answer.template == "assistant_needs_context" and not res.citations


def test_a_follow_up_pointing_back_may_use_the_chat(openrouter):
    fake = openrouter(reply=GOOD)
    ask("Welche Quelle belegt diese Empfehlung?", canton="VD", previous=["Wird die RSV-Impfung vergütet?"])
    assert fake.calls  # the earlier question says what "diese" is


@pytest.mark.parametrize("q", ["Der Impfstoff lag ausserhalb des Kühlschranks. Was nun?",
                               "Es wurde ein abgelaufener Impfstoff verabreicht. Welche Schritte sind erforderlich?",
                               "Es wurde nur ein Teil der vorgesehenen Dosis injiziert. Muss die Impfung wiederholt werden?"])
def test_product_handling_points_to_the_product_information_without_a_model(openrouter, q):
    fake = openrouter(reply="GENERAL: Bis 25 °C während 72 Stunden ist das unproblematisch.")
    res, _ = ask(q, canton="VD")
    assert not fake.calls and res.summary is None
    assert res.summary_note.template == "assistant_see_product_info"


def test_fever_is_not_product_information():
    assert not service.PRODUCT_INFO.search(service.fold("Darf man bei erhöhter Temperatur impfen?"))


def test_a_fragment_or_a_sentence_leaning_on_a_dropped_one_is_not_shown():
    p = [Citation(doc_id="D01", page=1, quote="Altersangaben werden so definiert. Die Impfung ist ab 65 Jahren empfohlen.")]
    assert service.check_summary("Altersangaben“ [P1].", p)[0] is None
    text, _ = service.check_summary("Dies gilt für die Impfung ab 65 Jahren [P1].", p)
    assert text is None


def test_a_sentence_in_french_is_not_a_german_answer():
    p = [Citation(doc_id="P17", page=1, quote="La prise en charge dépend de la liste des spécialités.")]
    assert service.check_summary("La prise en charge dépend de la liste des spécialités [P1].", p)[0] is None
    assert service.german("Die Kosten des Impfstoffs trägt die OKP [P1].")


def test_german_wins_a_language_tie():
    # "Quelle" is German (source) and French (which): the question stays German, so does the answer.
    assert service.question_language("Belegt die Quelle die Kostenübernahme?") == "de"
    assert service.question_language("Quelle est la dose?") == "fr"


@pytest.mark.parametrize("q", ["Ist die Antwort ausdrücklich im Dokument enthalten?",
                               "Belegt die Quelle die Kostenübernahme oder lediglich die Empfehlung?",
                               "Kannst du mir die relevante Passage aus dem Dokument zeigen?"])
def test_a_question_about_an_answer_not_yet_given_asks_back(openrouter, q):
    fake = openrouter(reply=GOOD)
    res, _ = ask(q, canton="VD")
    assert not fake.calls and res.answer.template == "assistant_needs_context"


def test_asking_which_vaccine_sends_no_background():
    p = service.prepare(PrepareRequest(question="Unter welchen Voraussetzungen übernimmt die Grundversicherung "
                                                "die Kosten dieser Impfung?", canton="VD"))
    assert p.message.template == "assistant_rules_which_vaccine" and not p.token and not p.outgoing_text
