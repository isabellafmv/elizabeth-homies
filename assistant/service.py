"""WP2: the counter assistant behind /assistant/search, /prepare and /ask.

prepare: route the question; for knowledge questions scrub it (layer 1 patterns,
layer 2 local detection model, layer 3 local rewrite; 2 and 3 when configured) and
add the coarse context. A configured layer that cannot run blocks sending (fail closed). Nothing is sent: the UI shows outgoing_text ("This is what leaves the
pharmacy") and only a click on Send calls ask.
ask: only accepts text signed by prepare (HMAC). Answers from document passages,
verbatim, or says "I don't know". With ASSISTANT_LLM=openrouter a model may search the
public documents for up to 3 rounds and answer with citations (assistant/llm.py); the answer
is checked here, deterministically, and dropped on any doubt (validate_summary). It is shown
with exactly the passages it cites; without it, all passages found are shown.
Stateless, nothing stored, nothing logged.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re

from assistant import detect, llm, rewrite
from assistant.detect import PLACEHOLDER, apply
from assistant.models import (
    AskRequest, AskResponse, LayerOut, PrepareRequest, PrepareResponse, RedactionOut, SearchRequest,
    SearchResponse,
)
from assistant.route import route, rule_topic
from assistant.scrub import lots_from_history, scrub
from assistant.search import search as bm25
from contracts.models import Citation, Text
from sources.store import enrich

QUESTION = llm.QUESTION
# Signs outgoing text for this process; set ASSISTANT_SECRET when running several workers.
_KEY = (os.environ.get("ASSISTANT_SECRET") or "").encode() or os.urandom(32)
MIN_SCORE = 2.0
FIRST_K = 5        # passages in the model's first round (only the cited ones are shown)  # below this a hit is noise: say "I don't know" instead


class NotPrepared(ValueError):
    """The text to send did not come from /prepare (or was changed after it)."""


def warm() -> None:
    """Load the local models at startup, so the first question is fast: layer 2 (GLiNER takes
    ~12 s) and layer 3 (Ollama loads its model on first use). A failure is not raised here:
    prepare reports the layer as unavailable and fails closed."""
    try:
        detect.detector()
    except detect.DetectorUnavailable:
        pass
    try:
        if (rw := rewrite.rewriter()) is not None:
            rw.warm()
    except rewrite.RewriterUnavailable:
        pass


def sign(text: str) -> str:
    return hmac.new(_KEY, text.encode(), hashlib.sha256).hexdigest()


def _passages(query: str, k: int) -> list[Citation]:
    return [enrich(Citation(doc_id=h.doc_id, page=h.page, quote=h.quote))
            for h in bm25(query, k) if h.score >= MIN_SCORE]


def search(req: SearchRequest) -> SearchResponse:
    return SearchResponse(passages=_passages(req.query, req.k))


def _layer1(text: str, req: PrepareRequest) -> str:
    names = list(req.known.names)
    dates = list(req.known.dates) + [h.date for h in req.facts.history if h.date]
    lots = list(req.known.lots) + lots_from_history(req.facts)
    return scrub(text, names=names, dates=dates, lots=lots, addresses=req.known.addresses)[0]


def _layer2(text: str, det) -> tuple[str, int]:
    return apply(text, det.detect(text)) if det else (text, 0)


def _placeholders(text: str) -> int:
    return len(PLACEHOLDER.findall(text))


def scrub_layers(question: str, req: PrepareRequest) -> tuple[str, list[LayerOut]]:
    """Layer 1 always; layer 2 and 3 when configured. A configured layer that cannot
    run is reported 'unavailable' and the caller must not issue a token (fail closed)."""
    text = _layer1(question, req)
    layers = [LayerOut(layer=1, name="patterns", status="applied", hits=_placeholders(text))]

    det, det_name = None, detect.configured()
    try:
        det = detect.detector()
    except detect.DetectorUnavailable:
        layers.append(LayerOut(layer=2, name=det_name, status="unavailable"))
    if det:
        text, hits = _layer2(text, det)
        layers.append(LayerOut(layer=2, name=det.name, status="applied", hits=hits))
    elif det_name in ("", "none", "off"):
        layers.append(LayerOut(layer=2, name="none", status="off"))

    rw_name = rewrite.configured()
    if rw_name in ("", "none", "off"):
        layers.append(LayerOut(layer=3, name="none", status="off"))
    elif any(x.status == "unavailable" for x in layers):
        layers.append(LayerOut(layer=3, name=rw_name, status="unavailable"))  # never rewrite unscrubbed text
    else:
        try:
            before = _placeholders(text)
            out = rewrite.rewriter().rewrite(text)
            # The rewrite is the least predictable step: it goes through layers 1 and 2 again.
            text = _layer2(_layer1(out, req), det)[0]
            layers.append(LayerOut(layer=3, name=rw_name, status="applied",
                                   hits=max(_placeholders(text) - before, 0)))
        except rewrite.RewriterUnavailable:
            layers.append(LayerOut(layer=3, name=rw_name, status="unavailable"))
    return text, layers


def prepare(req: PrepareRequest) -> PrepareResponse:
    r = route(req.question)
    if r.route == "rules":
        # Decided by the engine and the canton layer: point to the result card.
        return PrepareResponse(route="rules", topic=r.topic, vaccines=r.vaccines,
                               message=Text(template=f"assistant_rules_{r.topic}"))
    clean, layers = scrub_layers(req.question, req)
    # Only the scrubbed question: no coarse context line. The preview is exactly what leaves.
    text = QUESTION + clean
    red = [RedactionOut(kind=m.group(0)[1:-1].split(" ")[0], start=m.start() + len(QUESTION),
                        end=m.end() + len(QUESTION)) for m in PLACEHOLDER.finditer(clean)]
    down = [x for x in layers if x.status == "unavailable"]
    if down:  # fail closed: show the preview, never allow sending it
        message = Text(template="assistant_layer_unavailable", params={"layer": down[0].layer})
    else:
        message = Text(template="assistant_preview_ready", params={"n": len(red)})
    return PrepareResponse(
        route="model", vaccines=r.vaccines, message=message, outgoing_text=text,
        redactions=red, layers=layers, token=None if down else sign(text),
    )


def ask(req: AskRequest) -> AskResponse:
    if not hmac.compare_digest(sign(req.outgoing_text), req.token):
        raise NotPrepared
    question = req.outgoing_text.split("\n", 1)[0].removeprefix(QUESTION)
    r = route(question)
    if r.route == "rules":  # defence in depth: never answer "may I vaccinate" from documents
        return AskResponse(answer=Text(template=f"assistant_rules_{r.topic}"), citations=[])
    cites = _passages(_query(question), 3)
    if llm.configured() == "openrouter":  # more context in round 1, so a second round is rarely needed
        cites = _passages(_query(question), FIRST_K)
    res = llm.research(req.outgoing_text, cites, lambda terms: _passages(_query(terms), 3))
    if res is None:  # no model configured: the passages are the answer, as before
        return _answer(cites)
    out = _answer(res.passages)
    if res.failed:
        out.summary_note = Text(template="assistant_summary_unavailable")
    text = validate_summary(res.text or "", len(res.passages))
    if text:  # show the answer with exactly the passages it cites, renumbered [P1]..
        used = list(dict.fromkeys(int(i) for i in CITE.findall(text)))
        new_id = {old: n for n, old in enumerate(used, 1)}
        out = _answer([res.passages[i - 1] for i in used])
        out.summary = CITE.sub(lambda m: f"[P{new_id[int(m.group(1))]}]", text)
        out.model = res.model
    return out


def _query(text: str) -> str:
    return re.sub(r"\[[A-Z]+[^\]]*\]", " ", text)  # placeholders are not search terms


def _answer(cites: list[Citation]) -> AskResponse:
    if not cites:
        return AskResponse(answer=Text(template="assistant_no_passage"), citations=[])
    return AskResponse(answer=Text(template="assistant_answer_passages", params={"n": len(cites)}),
                       citations=cites)


# --- summary validation (deterministic; any doubt -> passages only) -----------------

CITE = re.compile(r"\[P(\d+)\]")
MAX_SENTENCES = 3
# Abbreviations whose period does not end a sentence (DE/FR/EN/IT documents and answers).
ABBREV = {"z", "b", "bzw", "vgl", "ca", "art", "abs", "bst", "lit", "nr", "s", "p", "dr", "ff", "etc",
          "e", "g", "i", "usw", "u", "a", "resp", "cf", "env", "ecc", "sig", "al"}


def sentences(text: str) -> list[str]:
    """Split into sentences; citations after the final period stay with their sentence."""
    text = re.sub(r"([.!?])((?:\s*\[P\d+\])+)", r"\2\1", text.strip())  # "x. [P1]" -> "x [P1]."
    out, start = [], 0
    for m in re.finditer(r"[.!?]\s+", text):
        word = re.findall(r"[\wÀ-ÿ]+$", text[start:m.start()])
        if word and (word[0].lower() in ABBREV or word[0].isdigit()):
            continue
        out.append(text[start:m.end()].strip())
        start = m.end()
    if text[start:].strip():
        out.append(text[start:].strip())
    return out


def validate_summary(text: str, n_passages: int) -> str | None:
    """The summary as shown, or None. Dropped when: NO_ANSWER or empty; a sentence without
    a citation; a citation id that was not sent; more than MAX_SENTENCES; or it reads as a
    rule answer (permission, schedule, due, coverage, co-administration: the result card's job)."""
    text = " ".join((text or "").split())
    if not text or text.upper().strip(" .") == llm.NO_ANSWER or llm.NO_ANSWER in text:
        return None
    parts = sentences(text)
    if not parts or len(parts) > MAX_SENTENCES:
        return None
    for sentence in parts:
        ids = [int(i) for i in CITE.findall(sentence)]
        if not ids or any(not 1 <= i <= n_passages for i in ids):
            return None
    if rule_topic(CITE.sub(" ", text)):
        return None
    return text
