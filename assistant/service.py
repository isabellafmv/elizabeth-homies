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
from engine.coadmin import notes_for, sourced_pairs
from assistant.search import fold, search as bm25
from assistant.search import index as search_index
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


def warm_search() -> None:
    """Build the BM25 index of the public documents at startup. Without data (fresh
    clone, no `make data`) there is nothing to index; search then fails as before."""
    try:
        search_index()
    except FileNotFoundError:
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
        # Decided by the engine and the canton layer: point to the result card. Same-visit
        # questions are answered here too, from the co-administration rules (never a model).
        if r.topic == "coadministration":
            return _coadmin_answer(r)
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


def _coadmin_answer(r) -> PrepareResponse:
    """Two or more vaccines named: every pair (sourced outcome or 'unknown'). Fewer: every
    pair a source names, so the pharmacist sees what is known; anything else is 'unknown'."""
    named = len(r.vaccines) >= 2
    notes = notes_for(r.vaccines) if named else sourced_pairs()
    notes = [n.model_copy(update={"citations": [enrich(c) for c in n.citations]}) for n in notes]
    template = "assistant_coadmin_pairs" if named else "assistant_coadmin_known_pairs"
    return PrepareResponse(route="rules", topic=r.topic, vaccines=r.vaccines,
                           message=Text(template=template), coadministration=notes)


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
    text, note = validate_summary(res.text or "", res.passages), None
    if text and (lang := question_language(question)) != "de":
        # Checked in German (the documents' language), then translated; the translation must
        # match the checked German sentence by sentence, else the German is shown with a note.
        translated = llm.translate(text, lang)
        if translation_matches(text, translated):
            text = " ".join(translated.split())
        else:
            note = Text(template="assistant_summary_in_german")
    if text:  # show the answer with exactly the passages it cites, renumbered [P1]..
        used = list(dict.fromkeys(int(i) for i in CITE.findall(text)))
        new_id = {old: n for n, old in enumerate(used, 1)}
        out = _answer([res.passages[i - 1] for i in used])
        out.summary = CITE.sub(lambda m: f"[P{new_id[int(m.group(1))]}]", text)
        out.model, out.summary_note = res.model, note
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


# Grounding: a cited sentence must also say what its passages say. Deterministic. The model
# answers in German (the documents' language), so numbers AND content words can be checked;
# a translation is then checked against that German answer (check_summary).
NUMBER_WORDS = {
    "eins": "1", "zwei": "2", "drei": "3", "vier": "4",
    "funf": "5", "sechs": "6", "sieben": "7", "acht": "8", "neun": "9", "zehn": "10", "zwolf": "12",
    "deux": "2", "trois": "3", "quatre": "4", "cinq": "5", "six": "6", "sept": "7", "huit": "8",
    "neuf": "9", "dix": "10", "douze": "12", "two": "2", "three": "3", "four": "4", "five": "5",
    "seven": "7", "eight": "8", "nine": "9", "ten": "10", "twelve": "12", "tre": "3",
    "quattro": "4", "cinque": "5", "sette": "7", "otto": "8", "nove": "9", "dieci": "10",
    "dodici": "12",
}  # not "eine" (article), "due" (English) or "sei" (German): they are words, not numbers
GERMAN = {"der",  # function words: not content "die", "das", "und", "ist", "sind", "nicht", "mit", "fur", "bei", "wird", "werden",
          "eine", "ein", "den", "dem", "von", "zu", "im", "auf", "nach", "ab", "oder"}
MIN_WORD = 5            # shorter words are mostly function words
MIN_OVERLAP = 0.6       # share of a sentence's content words found in its passages


def _numbers(text: str) -> set[str]:
    words = re.findall(r"\d+(?:[.,]\d+)?|[a-z]+", fold(text))
    return {NUMBER_WORDS.get(w, w).replace(",", ".") for w in words
            if w[0].isdigit() or w in NUMBER_WORDS}


def _stems(text: str) -> set[str]:
    return {w[:MIN_WORD] for w in re.findall(r"[a-z]+", fold(text)) if len(w) >= MIN_WORD}


def grounded(sentence: str, passages: list[Citation]) -> bool:
    """Every number of the sentence occurs in its passages, and the sentence shares most of
    its content words with them (it is German, like the passages: llm.SYSTEM_PROMPT rule 4).
    Number words count as numbers ('zwei' = 2)."""
    body = CITE.sub(" ", sentence)
    source = " ".join(c.quote for c in passages)
    if not _numbers(body) <= _numbers(source):
        return False
    words = re.findall(r"[a-z]+", fold(body))
    content = {w[:MIN_WORD] for w in words if len(w) >= MIN_WORD and w not in NUMBER_WORDS and w not in GERMAN}
    return not content or len(content & _stems(source)) / len(content) >= MIN_OVERLAP


def _checked(text: str, passages: list[Citation]) -> tuple[list[str] | None, str]:
    parts = sentences(text)
    if not parts:
        return None, "empty"
    if len(parts) > MAX_SENTENCES:
        return None, "too_long"
    for sentence in parts:
        ids = [int(i) for i in CITE.findall(sentence)]
        if not ids:
            return None, "uncited"
        if any(not 1 <= i <= len(passages) for i in ids):
            return None, "bad_id"
        if not grounded(sentence, [passages[i - 1] for i in ids]):
            return None, "ungrounded"
    if rule_topic(CITE.sub(" ", text)):
        return None, "rule_like"
    return parts, "ok"


def check_summary(text: str, passages: list[Citation]) -> tuple[str | None, str]:
    """(German summary or None, reason). Checked against the passages: citations, numbers,
    content words, rule wording. Reasons: ok, no_answer, empty, too_long, uncited, bad_id,
    ungrounded, rule_like."""
    text = " ".join((text or "").split())
    if not text or llm.NO_ANSWER in text:
        return None, "no_answer" if text else "empty"
    parts, reason = _checked(text, passages)
    return (text, "ok") if parts else (None, reason)


def translation_matches(german: str, translation: str | None) -> bool:
    """A translation of a checked German summary is shown only if it has the same sentences
    with the same citations and the same numbers, and no rule wording (coverage words excepted:
    the router's are stricter in other languages, "rembours*", and the German passed that check)."""
    if not translation:
        return False
    g, t = sentences(german), sentences(" ".join(translation.split()))
    if len(g) != len(t):
        return False
    for gs, ts in zip(g, t):
        if CITE.findall(gs) != CITE.findall(ts) or _numbers(CITE.sub(" ", gs)) != _numbers(CITE.sub(" ", ts)):
            return False
    return rule_topic(CITE.sub(" ", translation)) in (None, "coverage")


# Question language, deterministic: function words. German is the default (and the documents').
LANG_WORDS = {
    "fr": {"le", "la", "les", "est", "des", "une", "quel", "quelle", "pourquoi", "comment", "peut", "faut", "pas", "du", "au"},
    "it": {"il", "lo", "gli", "della", "perche", "quale", "come", "sono", "puo", "non", "una"},
    "en": {"the", "is", "are", "what", "why", "how", "which", "does", "can", "of", "for", "after"},
    "de": {"der", "die", "das", "ist", "wie", "warum", "welche", "wird", "werden", "und", "fur", "ab", "gilt"},
}


def question_language(question: str) -> str:
    words = set(re.findall(r"[a-z]+", fold(question)))
    best = max(LANG_WORDS, key=lambda lang: len(words & LANG_WORDS[lang]))
    return best if words & LANG_WORDS[best] else "de"


def validate_summary(text: str, passages: list[Citation]) -> str | None:
    """The summary as shown, or None: see check_summary. Any doubt -> passages only."""
    return check_summary(text, passages)[0]
