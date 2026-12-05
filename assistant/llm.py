"""Generate step of the counter assistant: up to MAX_ROUNDS rounds of searching the PUBLIC
documents, then a short answer that cites the passages it uses.

ASSISTANT_LLM=none (default): no model, passages only.
ASSISTANT_LLM=openrouter: OpenRouter chat completions (OpenAI-compatible).

The loop (research()):
  round 1: the model gets the question and the passages BM25 found for it.
  It replies with an answer citing [Pn], with NO_ANSWER, or with "SEARCH: <terms>".
  A search runs here, locally (assistant/search.py); only its new passages go back,
  numbered on from the last ([P4], [P5], ...). In the last round searching is over:
  answer or NO_ANSWER.

What is sent, and nothing else (see payload(), follow_up(), tests/test_llm.py):
  - the scrubbed question line of the signed outgoing_text ("Question: ..."),
  - passages from the public documents, numbered [P1]..[Pn],
  - the model's own earlier replies in this conversation (its search terms).
Never PatientFacts, history, session values or the coarse context.

Every request asks OpenRouter for zero data retention and no data collection
(provider.zdr, provider.data_collection) and pins the provider (default: Mistral's
own API). Only the hosts openrouter.ai and eu.openrouter.ai are accepted:
OPENROUTER_BASE_URL=https://eu.openrouter.ai/api/v1 switches to EU in-region
routing (Business plan) with no other change.

The model decides nothing: assistant/service.py validates its text
deterministically and drops it on any doubt. Nothing is logged, the key is
read from the environment per call and never printed.
"""
from __future__ import annotations

import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable, Protocol
from urllib.parse import urlparse

from contracts.models import Citation

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
ALLOWED_HOSTS = {"openrouter.ai", "eu.openrouter.ai"}
# Mistral's own API (Mistral AI, Paris) is listed by OpenRouter as a ZDR provider for
# this model; see README "Where AI is used" for the check and the alternatives. Small,
# not Large: up to three calls must fit in BUDGET_S, and a 3-sentence answer from given
# passages doesn't need the larger model (the validation catches a bad one).
DEFAULT_MODEL = "mistralai/mistral-small-2603"
DEFAULT_PROVIDER = "mistral"
TIMEOUT_S = 8.0           # per request
BUDGET_S = 18.0           # hard limit for everything ask() sends to the model: the question's
                          # translation, all rounds, the answer's translation; + prepare's rewrite (8 s) < 30 s
MIN_ROUND_S = 3.0         # don't start a round with less time than this left
MAX_ROUNDS = 3            # model calls per question, searches included
MAX_QUERY = 200           # characters of a model search request
MAX_TOKENS = 200          # 3 cited sentences fit; fewer tokens, faster answer
TRANSLATE_TIMEOUT_S = 8.0 # the separate translation call (only for questions not in German)
TO_GERMAN_MAX_S = 4.0     # the question into German: one short line, must leave time for the answer
BACK_RESERVE_S = 4.0      # of BUDGET_S, kept free for translating the answer back
MIN_CALL_S = 1.5          # don't start a translation with less time than this left
NO_ANSWER = "NO_ANSWER"
GENERAL = "GENERAL:"     # an answer from the model's general knowledge, not from the passages
QUESTION = "Question: "
EARLIER = "Earlier question: "   # the chat's earlier questions, scrubbed, for follow-ups
MAX_EARLIER = 3

SYSTEM_PROMPT = f"""You answer a pharmacist's question. You get passages of official Swiss vaccination documents.
Lines starting with 'Earlier question:' are the pharmacist's earlier questions in this chat, for context only (e.g. 'und bei Männern?' refers to them). Answer the 'Question:' line.
Rules:
1. If the passages answer the question, answer from them only, close to their wording.
2. Then end every sentence with the citation of the passage it comes from, e.g. [P1] or [P1][P3]. Use only the passage ids given. Never add a sentence the passages do not say.
3. At most 3 sentences.
4. Write the answer in German, whatever the language of the question. Never add a translation: that is done separately.
5. Never say whether this patient should, may or can be vaccinated, when, or whether it is covered for them. That is decided elsewhere. You may still give the general facts behind such a question (e.g. the recommended vaccination period, who the recommendation is for), as the documents state them.
6. If the passages do not answer the question and you may still search, reply exactly
SEARCH: <search terms>
on one line, with German search terms (the documents are in German). You get the passages found.
You have {MAX_ROUNDS} turns in all, searches included.
7. If the documents do not answer the question (after searching, or clearly off their topic, e.g. how a vaccine works), answer from reliable general medical knowledge. Never do this for what a passage you got says: answer that from the passage, with its citation (rules 1-2). Reply with
GENERAL: <answer>
in German, at most 3 sentences, without citations. Never invent figures, doses, dates or Swiss rules you are not sure of; rule 5 still applies. Name vaccines, never products or brands.
8. Only if you do not know the answer reliably, reply exactly NO_ANSWER and nothing else."""
SEARCH_RE = re.compile(r"^SEARCH:\s*(.+)$")


@dataclass
class Research:
    text: str | None                 # final model text (unvalidated) or None: no answer
    model: str                       # model id that wrote it
    passages: list[Citation]         # every passage sent, in [P1]..[Pn] order
    rounds: int = 0                  # model calls made
    failed: bool = False             # configuration, network, timeout, HTTP error or out of time


class LLMUnavailable(Exception):
    """Not configured correctly, or the call failed: show passages only + 'summary unavailable'."""


class Transport(Protocol):
    def post(self, url: str, headers: dict[str, str], body: dict, timeout: float) -> tuple[int, dict]: ...


class UrllibTransport:
    """Standard library HTTP, no new dependency. No retries, no logging."""

    def post(self, url, headers, body, timeout):
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, {}


def configured() -> str:
    return (os.environ.get("ASSISTANT_LLM") or "none").strip().lower()


def settings() -> dict:
    """Effective configuration (never includes the key). Raises LLMUnavailable on a bad host."""
    base = (os.environ.get("OPENROUTER_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    u = urlparse(base)
    if u.scheme != "https" or u.hostname not in ALLOWED_HOSTS:
        raise LLMUnavailable("base_url")
    provider = os.environ.get("OPENROUTER_PROVIDER", DEFAULT_PROVIDER).strip()
    return {"base_url": base, "model": os.environ.get("OPENROUTER_MODEL") or DEFAULT_MODEL,
            "provider": provider}


def question_line(outgoing_text: str) -> str:
    """The question line, then the earlier questions of the chat (each scrubbed like it), and
    nothing else of the signed text: any other line is refused."""
    lines = outgoing_text.split("\n")
    if not lines[0].startswith(QUESTION) or not all(x.startswith(EARLIER) for x in lines[1:]):
        raise LLMUnavailable("no_question_line")
    return "\n".join(lines[: 1 + MAX_EARLIER])


def numbered(passages: list[Citation], start: int = 1) -> str:
    return "\n".join(f"[P{i}] {c.doc_id}, p. {c.page}: {c.quote}" for i, c in enumerate(passages, start))


def first_message(outgoing_text: str, passages: list[Citation]) -> str:
    return f"{question_line(outgoing_text)}\n\nPassages:\n{numbered(passages) or '(none found)'}"


def follow_up(new: list[Citation], start: int, last: bool) -> str:
    """The user turn after a SEARCH: only the new passages, numbered on from `start`."""
    found = f"Passages:\n{numbered(new, start)}" if new else "No new passages found."
    return found + ("\n\nNo more searches: answer from the passages, or with GENERAL: (rule 7), or reply NO_ANSWER." if last else "")


def body(messages: list[dict], model: str, provider: str) -> dict:
    """The complete request body. tests/test_llm.py asserts it exactly."""
    routing: dict = {"zdr": True, "data_collection": "deny"}
    if provider:
        routing |= {"only": [provider], "allow_fallbacks": False}
    return {"model": model, "messages": messages, "temperature": 0, "max_tokens": MAX_TOKENS,
            "stream": False, "provider": routing}


def payload(outgoing_text: str, passages: list[Citation], model: str, provider: str) -> dict:
    """The first request of a question."""
    return body([{"role": "system", "content": SYSTEM_PROMPT},
                 {"role": "user", "content": first_message(outgoing_text, passages)}], model, provider)


def search_terms(text: str) -> str | None:
    """'SEARCH: terms' -> terms (one line, at most MAX_QUERY characters), else None."""
    m = SEARCH_RE.match(text.strip())
    if not m or "\n" in m.group(1):
        return None
    return m.group(1).strip()[:MAX_QUERY] or None


def now() -> float:
    """The clock every budget is measured with (tests replace it)."""
    return time.monotonic()


def research(outgoing_text: str, passages: list[Citation], search: Callable[[str], list[Citation]],
             transport: Transport | None = None, clock: Callable[[], float] | None = None,
             budget: float | None = None) -> Research | None:
    """None when no model is configured (passages only, as before). Otherwise at most
    MAX_ROUNDS model calls within `budget` seconds (default BUDGET_S) in all; `search` runs locally. Never
    raises: a failure or running out of time sets `failed` and keeps the passages found so far."""
    if configured() != "openrouter":
        return None
    clock = clock or now
    deadline = clock() + (BUDGET_S if budget is None else budget)
    sent = list(passages)
    out = Research(text=None, model="none", passages=sent)
    try:
        cfg = settings()
        key = os.environ.get("OPENROUTER_API_KEY") or ""
        if not key:
            raise LLMUnavailable("no_key")
        out.model = cfg["model"]
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        messages = payload(outgoing_text, sent, cfg["model"], cfg["provider"])["messages"]
        http = transport or UrllibTransport()
        for rnd in range(1, MAX_ROUNDS + 1):
            left = deadline - clock()
            if left < MIN_ROUND_S:
                raise LLMUnavailable("out_of_time")
            out.rounds = rnd
            text, out.model = _call(http, cfg, headers, body(messages, cfg["model"], cfg["provider"]),
                                    min(TIMEOUT_S, left))
            terms = search_terms(text)
            if terms is None:              # an answer or NO_ANSWER: validated by the caller
                out.text = text
                return out
            if rnd == MAX_ROUNDS:          # asked to search when it may not: no answer
                return out
            have = {(c.doc_id, c.page, c.quote) for c in sent}
            new = [c for c in search(terms) if (c.doc_id, c.page, c.quote) not in have]
            messages += [{"role": "assistant", "content": f"SEARCH: {terms}"},
                         {"role": "user", "content": follow_up(new, len(sent) + 1, rnd + 1 == MAX_ROUNDS)}]
            sent.extend(new)
    except LLMUnavailable:
        out.failed, out.text = True, None
    return out


LANGUAGES = {"fr": "French", "it": "Italian", "en": "English"}
TRANSLATE_PROMPT = """Translate the German text into {language}.
Keep every citation such as [P1] exactly as it is, at the end of the same sentence.
Keep every number. Add nothing, leave nothing out. Reply with the translation only."""


def _translate_timeout(timeout: float | None) -> float | None:
    """TRANSLATE_TIMEOUT_S, or less if less time is left; None if too little to start a call."""
    t = TRANSLATE_TIMEOUT_S if timeout is None else min(timeout, TRANSLATE_TIMEOUT_S)
    return t if t >= MIN_CALL_S else None


def translate(german: str, lang: str, transport: Transport | None = None, timeout: float | None = None) -> str | None:
    """Translate an answer that ALREADY passed the checks (assistant/service.py) into the
    question's language. Sends only that German text: no question, no passages, nothing about
    the patient. None on any failure or with too little time left (`timeout`: what the
    question's budget still allows); the caller then checks the translation against the German."""
    if configured() != "openrouter" or lang not in LANGUAGES or (limit := _translate_timeout(timeout)) is None:
        return None
    try:
        cfg = settings()
        key = os.environ.get("OPENROUTER_API_KEY") or ""
        if not key:
            return None
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        messages = [{"role": "system", "content": TRANSLATE_PROMPT.format(language=LANGUAGES[lang])},
                    {"role": "user", "content": german}]
        return _call(transport or UrllibTransport(), cfg, headers,
                     body(messages, cfg["model"], cfg["provider"]), limit)[0]
    except LLMUnavailable:
        return None


TO_GERMAN_PROMPT = """Translate the pharmacist's question into German, the language of the official documents.
Keep vaccine and disease names, numbers and placeholders such as [NAME] or [DATE] exactly as they are.
Add nothing, answer nothing. Reply with the German question only, on one line."""
MAX_QUESTION_CHARS = 400


def to_german(question: str, transport: Transport | None = None, timeout: float | None = None) -> str | None:
    """A French, English or Italian question in German, so it takes the same path as a German
    one (search, answer, checks) and gets the same answer. Sends only that question, already
    scrubbed and shown as sent: nothing new about the patient. None on any failure or on a
    reply that is not one plain line, or with too little time left (`timeout`); the caller then
    goes on with the original question."""
    if configured() != "openrouter" or (limit := _translate_timeout(timeout)) is None:
        return None
    try:
        cfg = settings()
        key = os.environ.get("OPENROUTER_API_KEY") or ""
        if not key:
            return None
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        messages = [{"role": "system", "content": TO_GERMAN_PROMPT},
                    {"role": "user", "content": question}]
        text = _call(transport or UrllibTransport(), cfg, headers,
                     body(messages, cfg["model"], cfg["provider"]), limit)[0]
    except LLMUnavailable:
        return None
    text = " ".join((text or "").split()).strip().strip('"')
    if not text or len(text) > MAX_QUESTION_CHARS or text.startswith((QUESTION, EARLIER, "SEARCH:", GENERAL, NO_ANSWER)):
        return None
    return text


_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="llm")


def _call(http: Transport, cfg: dict, headers: dict, req: dict, timeout: float) -> tuple[str, str]:
    """One request, hard-capped at `timeout` seconds. The socket timeout alone only bounds each
    read, so the call runs in a worker and we stop waiting at the limit (the worker ends on its own
    socket timeout; its answer is discarded)."""
    fut = _POOL.submit(http.post, f"{cfg['base_url']}/chat/completions", headers, req, timeout)
    try:
        status, data = fut.result(timeout=timeout)
    except FutureTimeout as e:
        raise LLMUnavailable("timeout") from e
    except (OSError, TimeoutError, ValueError) as e:  # URLError, socket timeout, bad JSON
        raise LLMUnavailable("transport") from e
    if status != 200:
        raise LLMUnavailable(f"http_{status}")
    try:
        text = data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as e:
        raise LLMUnavailable("malformed") from e
    return re.sub(r"[ \t\r\f\v]+", " ", text).strip(), data.get("model") or cfg["model"]
