"""Generate step of the counter assistant: a short summary of the retrieved PUBLIC passages.

ASSISTANT_LLM=none (default): no model, passages only.
ASSISTANT_LLM=openrouter: OpenRouter chat completions (OpenAI-compatible).

What is sent, and nothing else (see payload(), tests/test_llm.py):
  - the scrubbed question line of the signed outgoing_text ("Question: ..."),
  - the retrieved passages from the public documents, numbered [P1]..[Pn].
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
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlparse

from contracts.models import Citation

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
ALLOWED_HOSTS = {"openrouter.ai", "eu.openrouter.ai"}
# Mistral's own API (Mistral AI, Paris) is listed by OpenRouter as a ZDR provider for
# this model; see README "Where AI is used" for the check and the alternatives.
DEFAULT_MODEL = "mistralai/mistral-large-2512"
DEFAULT_PROVIDER = "mistral"
TIMEOUT_S = 10.0
MAX_TOKENS = 300
NO_ANSWER = "NO_ANSWER"
QUESTION = "Question: "

SYSTEM_PROMPT = """You summarise passages from official Swiss vaccination documents for a pharmacist.
Rules:
1. Answer only from the passages. Use no other knowledge.
2. End every sentence with the citation of the passage it comes from, e.g. [P1] or [P1][P3]. Use only the passage ids given.
3. At most 3 sentences.
4. Answer in the language of the question.
5. Never say whether this patient should, may or can be vaccinated, when, or whether it is covered for them. That is decided elsewhere.
6. If the passages do not answer the question, reply exactly NO_ANSWER and nothing else."""


@dataclass(frozen=True)
class Summary:
    text: str        # raw model text; assistant/service.py validates it before anyone sees it
    model: str       # model id that wrote it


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
    """Only the first line, and only if it is the question line: nothing else of the signed text leaves."""
    line = outgoing_text.split("\n", 1)[0]
    if not line.startswith(QUESTION):
        raise LLMUnavailable("no_question_line")
    return line


def payload(outgoing_text: str, passages: list[Citation], model: str, provider: str) -> dict:
    """The complete request body. tests/test_llm.py asserts it exactly."""
    numbered = "\n".join(f"[P{i}] {c.doc_id}, p. {c.page}: {c.quote}" for i, c in enumerate(passages, 1))
    routing: dict = {"zdr": True, "data_collection": "deny"}
    if provider:
        routing |= {"only": [provider], "allow_fallbacks": False}
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"{question_line(outgoing_text)}\n\nPassages:\n{numbered}"},
        ],
        "temperature": 0,
        "max_tokens": MAX_TOKENS,
        "stream": False,
        "provider": routing,
    }


def summarise(outgoing_text: str, passages: list[Citation],
              transport: Transport | None = None) -> Summary | None:
    """None when no model is configured (passages only, as before).
    Raises LLMUnavailable on bad configuration, timeout, network error or a non-200 answer."""
    if configured() != "openrouter":
        return None
    cfg = settings()
    key = os.environ.get("OPENROUTER_API_KEY") or ""
    if not key:
        raise LLMUnavailable("no_key")
    body = payload(outgoing_text, passages, cfg["model"], cfg["provider"])
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    try:
        status, data = (transport or UrllibTransport()).post(
            f"{cfg['base_url']}/chat/completions", headers, body, TIMEOUT_S)
    except (OSError, TimeoutError, ValueError) as e:  # URLError, socket timeout, bad JSON
        raise LLMUnavailable("transport") from e
    if status != 200:
        raise LLMUnavailable(f"http_{status}")
    try:
        text = data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as e:
        raise LLMUnavailable("malformed") from e
    return Summary(text=re.sub(r"\s+", " ", text).strip(), model=data.get("model") or cfg["model"])
