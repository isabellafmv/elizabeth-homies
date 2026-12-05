"""Layer 3 (optional): a small LOCAL language model rewrites the scrubbed question
into a general form. docs/counter-assistant.md §3.3.

Least predictable step, so: it runs after layers 1-2, its output goes through
layers 1-2 again, and the pharmacist still sees it in the preview. Only a model
on this machine (Ollama on localhost) is allowed; any other host is refused.

Configure with ASSISTANT_REWRITER = none (default) | ollama,
ASSISTANT_OLLAMA_MODEL (default llama3.2:3b), ASSISTANT_OLLAMA_URL (default http://localhost:11434).
If configured but not reachable, `RewriterUnavailable` makes the assistant fail closed.
"""
from __future__ import annotations

import json
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from urllib.parse import urlparse

OLLAMA_URL = os.environ.get("ASSISTANT_OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("ASSISTANT_OLLAMA_MODEL", "llama3.2:3b")
TIMEOUT_S = 8          # prepare must leave room for /ask within the 30 s answer time
KEEP_ALIVE = "30m"      # keep the model loaded between questions
MAX_WORDS_OUT = 120     # num_predict: a one-line question, not an essay
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

PROMPT = """Rewrite the pharmacist's question below as a short, general question about vaccination.
Rules:
- Remove anything that could identify a person: names, places, employers, exact dates, numbers.
- Keep placeholders in square brackets exactly as they are, e.g. [NAME], [AGE 65–69].
- Keep the medical content and the language of the question.
- Output only the rewritten question, nothing else.

Question: {question}"""


class RewriterUnavailable(RuntimeError):
    """A rewriter is configured but cannot run, or returned something unusable."""


_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="rewrite")


def _post(url: str, body: bytes, timeout: float) -> dict:
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # localhost only (checked by the caller)
        return json.loads(r.read())


def _post_capped(url: str, body: bytes, timeout: float) -> dict:
    """At most `timeout` seconds in all: the socket timeout alone only bounds each read."""
    fut = _POOL.submit(_post, url, body, timeout)
    try:
        return fut.result(timeout=timeout)
    except FutureTimeout as e:
        raise RewriterUnavailable("ollama: timeout") from e


class OllamaRewriter:
    name = "ollama"

    def __init__(self, url: str = OLLAMA_URL, model: str = OLLAMA_MODEL):
        if urlparse(url).hostname not in LOCAL_HOSTS:
            raise RewriterUnavailable("rewriter must run on this machine (localhost)")
        self.url, self.model = url.rstrip("/"), model

    def rewrite(self, question: str) -> str:
        body = json.dumps({"model": self.model, "prompt": PROMPT.format(question=question), "stream": False,
                           "keep_alive": KEEP_ALIVE,
                           "options": {"temperature": 0, "num_predict": MAX_WORDS_OUT}}).encode()
        try:
            out = _post_capped(f"{self.url}/api/generate", body, TIMEOUT_S)["response"].strip()
        except RewriterUnavailable:
            raise
        except Exception as e:
            raise RewriterUnavailable(f"ollama: {type(e).__name__}") from e
        # A rewrite that is empty or balloons is not a rewrite: fail closed.
        if not out or len(out) > 3 * len(question) + 200:
            raise RewriterUnavailable("ollama: unusable output")
        return out.splitlines()[0].strip() if "\n" in out else out


    def warm(self) -> None:
        """Load the model into memory now (an empty prompt only loads it), not on the first question."""
        body = json.dumps({"model": self.model, "prompt": "", "keep_alive": KEEP_ALIVE}).encode()
        req = urllib.request.Request(f"{self.url}/api/generate", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:  # startup only; localhost (checked above)
                r.read()
        except Exception as e:
            raise RewriterUnavailable(f"ollama: {type(e).__name__}") from e


def configured() -> str:
    return os.environ.get("ASSISTANT_REWRITER", "none").strip().lower()


def rewriter():
    """The configured rewriter, or None when layer 3 is off. Raises RewriterUnavailable."""
    name = configured()
    if name in ("", "none", "off"):
        return None
    if name == "ollama":
        return OllamaRewriter()
    raise RewriterUnavailable(f"unknown rewriter {name!r}")
