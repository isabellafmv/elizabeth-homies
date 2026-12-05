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

from assistant import detect, llm, rewrite, risk_table
from assistant.detect import PLACEHOLDER, apply
from assistant.models import (
    SummaryPart,
    AskRequest, AskResponse, LayerOut, PrepareRequest, PrepareResponse, RedactionOut, RiskRowOut, SearchRequest,
    SearchResponse,
)
from assistant.route import VACCINE_WORDS, age_in, overview, route_in_chat, rule_topic, sex_in, vaccines_in
from assistant.scrub import lots_from_history, scrub
from engine.coadmin import notes_for, sourced_pairs
from assistant.search import fold, search as bm25
from assistant.search import index as search_index
from api.service import answer_for
from contracts.models import Citation, EvaluateRequest, PatientFacts, Text, Vaccine
from sources.store import enrich

QUESTION = llm.QUESTION
# Signs outgoing text for this process; set ASSISTANT_SECRET when running several workers.
_KEY = (os.environ.get("ASSISTANT_SECRET") or "").encode() or os.urandom(32)
MIN_SCORE = 2.0
SEARCH_K = 5       # passages per search the model asks for (rounds 2 and 3): 3 left 1-2 new ones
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


# RSV: the infants' monoclonal antibodies (not a vaccine) vs. the vaccination of adults / in pregnancy.
RSV_MAB = re.compile(r"\bmak\b|\bmabs?\b|monoklonal|monoclonal|monoclonaux|monoclonali|nirsevimab|"
                     r"beyfortus|palivizumab|clesrovimab|enflonsia")
INFANTS = re.compile(r"saugling|baby|babies|neugebor|\bkind|infant|newborn|nourrisson|bebe|neonat|"
                     r"lattant|bambin|antikorper|antibod|anticorps|anticorp|\bmabs?\b|\bmak\b|monoklon|monoclon")

BABIES = re.compile(r"saugling|neugebor|infant|newborn|nourrisson|lattant|neonat|kleinkind|\bkinder\b")
ADULTS = re.compile(r"erwachsen|schwanger|adult|enceinte|grossesse|incinta|gravidanz|pregnan|matern|"
                    r"\b(60|65|75) (jahr|ans|anni|years)")


def _passages(query: str, k: int) -> list[Citation]:
    """The k best passages. A query naming one of the eight vaccines prefers passages that
    name it too ("Mindestabstand Covid" -> the COVID-19 schedule, not an infant pneumococcal
    one with the same words); the others follow, in BM25 order. An RSV vaccination query puts
    passages on the infants' antibodies last (rsv_adults)."""
    hits = [h for h in bm25(query, k * 3) if h.score >= MIN_SCORE]
    vs = vaccines_in(query)
    pats = [re.compile(VACCINE_WORDS[v]) for v in vs]
    if pats:
        hits.sort(key=lambda h: not any(p.search(fold(h.quote)) for p in pats))  # stable: BM25 order kept
    if rsv_adults(query, vs):  # only about the antibodies: last (a passage on both stays)
        hits.sort(key=lambda h: mab_only(h))
    return [enrich(Citation(doc_id=h.doc_id, page=h.page, quote=h.quote)) for h in hits[:k]]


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
    r = route_in_chat(req.question, req.previous[-llm.MAX_EARLIER:])
    if r.topic == "risk_table":
        return _risk_answer(r, req)
    if r.topic == "overview":
        # A list over the eight vaccines: the rules only, nothing is sent (a model's list
        # leaves vaccines out, and nothing it adds may stand beside the cards unchecked).
        return _overview(r, req)
    if r.route == "rules":
        # Decided by the engine and the canton layer, never a model: same-visit questions from
        # the co-administration rules, the others from the engine for the vaccines named.
        out = _coadmin_answer(r) if r.topic == "coadministration" else _rules_answer(r, req)
        if out.message.template == "assistant_rules_which_vaccine":
            return out  # it asks which vaccine: background about some vaccine would contradict it
        # The documents may still explain the background (e.g. the flu season): the same
        # scrubbed preview as a knowledge question, sent only on click. The model's summary
        # is checked as always, and any rule-like sentence drops it (check_summary).
        return out.model_copy(update=_outgoing(req, r).model_dump(
            include={"outgoing_text", "redactions", "layers", "token"}))
    return _outgoing(req, r)


def _rules_answer(r, req: PrepareRequest) -> PrepareResponse:
    answers = []
    if r.vaccines and req.canton:
        er = EvaluateRequest(profile={"canton": req.canton}, facts=req.facts, today=req.today)
        answers = [answer_for(er, v) for v in r.vaccines]
        for a in answers:
            a.citations = [enrich(c) for c in a.citations]
    template = "assistant_rules_answer" if answers else f"assistant_rules_{r.topic}"
    if not r.vaccines and req.canton:
        # "Darf ich diese Impfung hier geben?": the rules answer per vaccine, so ask which one
        # (a follow-up "Grippe" is then the same rule question for it, route_in_chat).
        template = "assistant_rules_which_vaccine"
    return PrepareResponse(route="rules", topic=r.topic, vaccines=r.vaccines,
                           message=Text(template=template), answers=answers)


def _risk_rows(question: str) -> tuple[list[RiskRowOut], list[Citation]]:
    rows = [RiskRowOut(id=x.id, vaccines=list(x.vaccines), stage=list(x.stage), citation=enrich(x.citation),
                       footnote=enrich(x.footnote) if x.footnote else None)
            for x in risk_table.rows_for(question)]
    c = risk_table.citations()
    sources = [enrich(c[k]) for k in ("title", "remark_stage", "remark_basic")] if rows else []
    return rows, sources


def _risk_answer(r, req: PrepareRequest) -> PrepareResponse:
    """Impfplan Tabelle 5 for the conditions the question names (or, for a short follow-up such as
    "und bei Leberzirrhose?", the new one). None named: ask which condition. Nothing is sent."""
    rows, sources = _risk_rows(req.question)
    template = "assistant_risk_table" if rows else "assistant_risk_table_which_condition"
    return PrepareResponse(route="rules", topic="risk_table", vaccines=r.vaccines, message=Text(template=template),
                           risk_rows=rows, risk_sources=sources)


def _overview(r, req: PrepareRequest) -> PrepareResponse:
    """Which vaccines, for an age or for the session's patient: the engine's card for each of
    the eight (or the vaccines a follow-up names). An age in the question (or, for a follow-up,
    in the last earlier question that has one) is an example person: that age, no documented
    vaccinations, every other fact unknown, so the cards say what it depends on. Without an age
    and without a patient in the session: ask for the age (rule 3, never guess)."""
    # A question of its own ("Welche Impfungen braucht sie?") stands alone: it means the session's
    # patient. Only a follow-up ("und Covid?", "65") takes the age from the earlier questions.
    asked = [req.question] if overview(req.question) else [req.question, *reversed(req.previous)]
    age = next((a for q in asked if (a := age_in(q)) is not None), None)
    sex = next((s for q in asked if (s := sex_in(q)) != "unknown"), "unknown")
    patient = req.facts.birth_date is not None or req.facts.age is not None
    out = PrepareResponse(route="rules", topic="overview", vaccines=r.vaccines,
                          message=Text(template="assistant_rules_overview"))
    # "65-jährig mit Diabetes": the cards for the age, and the table's row for the condition.
    out.risk_rows, out.risk_sources = _risk_rows(req.question)
    if not req.canton:
        return out
    if age is None and not patient:
        out.message = Text(template="assistant_overview_need_age")
        return out
    facts = req.facts
    if age is not None:
        facts = PatientFacts(age=age, sex=sex, has_record="yes")
        out.example_facts = facts
        out.message = Text(template="assistant_overview_example", params={"age": age})
    else:
        out.message = Text(template="assistant_rules_answer")
    er = EvaluateRequest(profile={"canton": req.canton}, facts=facts, today=req.today)
    out.answers = [answer_for(er, v) for v in (r.vaccines or list(Vaccine))]
    for a in out.answers:
        a.citations = [enrich(c) for c in a.citations]
    return out


def _outgoing(req: PrepareRequest, r) -> PrepareResponse:
    # Only the scrubbed question, and the chat's earlier questions scrubbed the same way, one
    # per line: no context line, no facts. What is shown as sent is exactly what leaves.
    lines = [(QUESTION, req.question)] + [(llm.EARLIER, q) for q in reversed(req.previous[-llm.MAX_EARLIER:])]
    text, red, layers = "", [], []
    for prefix, q in lines:
        clean, ls = scrub_layers(" ".join(q.split()), req)
        text += ("\n" if text else "") + prefix
        start = len(text)
        red += [RedactionOut(kind=m.group(0)[1:-1].split(" ")[0], start=m.start() + start,
                             end=m.end() + start) for m in PLACEHOLDER.finditer(clean)]
        text += clean
        layers = layers or ls
        if any(x.status == "unavailable" for x in ls):
            layers = ls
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


# What to do in an acute reaction is not in the public documents, and a stitched-together
# summary ("bei Anaphylaxie verschieben") is dangerous: passages only, plus a fixed note.
_MANAGE = r"(was tun|was mache|was machen|wie verhalte|wie reagiere|wie handle|what (to|should i) do|how to (treat|handle|react)|" \
          r"que faire|comment reagir|cosa fare|come comportarsi|behandl\w*|treat\w*|traiter|trattare)"
_ACUTE = r"(anaphyla\w*|allergisch\w* (reaktion|schock)|schock|ohnmacht|ohnmachtig|kollaps|bewusstlos|synkope|" \
         r"faint\w*|syncope|evanoui\w*|malaise|svenimento|svien\w*|collasso)"
EMERGENCY = re.compile(rf"\b(notfall\w*|emergency|urgence|emergenza|adrenalin\w*|epinephrin\w*)\b|"
                       rf"\b{_MANAGE}\b.*\b{_ACUTE}|\b{_ACUTE}.*\b{_MANAGE}\b")


def _in_german(question: str, timeout: float | None = None) -> str:
    """The question in German (llm.to_german), or as asked if it is German, no model is set,
    the translation failed or ran out of `timeout`, or it changed the placeholders (nothing may
    be added or lost)."""
    if question_language(question) == "de" or EMERGENCY.search(fold(question)):
        return question
    german = llm.to_german(question, timeout=timeout)
    if not german or sorted(PLACEHOLDER.findall(german)) != sorted(PLACEHOLDER.findall(question)):
        return question
    return german


# "dieser Impfstoff", "diese Person", "die zitierte Passage": the question points at something
# the chat has not named. Without an earlier question there is nothing it can refer to.
POINTS_BACK = re.compile(r"\b(dies(e|er|es|em|en)?|die (genannte|betreffende|verwendete|zitierte)\w*|"
                         r"der (genannte|betreffende|verwendete|zitierte)\w*|das (genannte|betreffende)\w*|"
                         r"this|that|these|ce|cet|cette|ces|questo|questa|questi|queste|"
                         # about an answer or a source not yet given: "Ist die Antwort im Dokument
                         # enthalten?", "Belegt die Quelle …?", "die relevante Passage aus dem Dokument"
                         r"(die|der|deine|ihre) (antwort|quelle|aussage|passage|fundstelle)|"
                         r"(im|dem|des|das) dokument\w*|the (answer|source|passage)|la (reponse|source)|"
                         r"la (risposta|fonte))\b")
# Product handling and vaccination errors: the product information (Fachinformation) answers these,
# not the plan or the KLV. Storage, cold chain, reconstitution, expiry, wrong dose, wrong product.
PRODUCT_INFO = re.compile(r"fachinformation|swissmedicinfo|packungsbeilage|kuhlschrank|kuhlkette|eingefroren|"
                          r"gefror\w*|lagerung|gelagert|rekonstitu\w*|losungsmittel|geoffnet|offnen|"
                          r"abgelaufen\w*|verfall\w*|versehentlich|falsche[nmrs]? (impfstoff|dosis|formulierung)|"
                          r"kinderformulierung|applikationsweg|teil der (vorgesehenen )?dosis|hohere als|"
                          r"wechselwirkung\w*|bestandteil\w*|impffehler|product information|storage|fridge|"
                          r"frozen|expired|notice d'emballage|frigo|congel\w*|perime|scadut\w*|foglietto")


def ask(req: AskRequest) -> AskResponse:
    """_ask, and never an answer without a written sentence: when no checked summary is left
    and no note says why, a fixed note does (template id, no model): which vaccine or statement
    is meant, the product information, or plainly that the documents don't answer it."""
    out = _ask(req)
    if out.summary or out.summary_note is not None or out.answer.template == "assistant_needs_context":
        return out
    if llm.configured() != "openrouter":
        return out  # no model: the passages are the answer, as before (assistant_answer_passages says so)
    out.summary_note = Text(template="assistant_no_answer_written")
    return out


def _ask(req: AskRequest) -> AskResponse:
    if not hmac.compare_digest(sign(req.outgoing_text), req.token):
        raise NotPrepared
    lines = req.outgoing_text.split("\n")
    question = lines[0].removeprefix(QUESTION)
    earlier = [x.removeprefix(llm.EARLIER) for x in lines[1:]]
    q = fold(question)
    if POINTS_BACK.search(q) and not vaccines_in(q) and not earlier:
        # "Welche Quelle belegt diese Empfehlung?" as the chat's first question: nothing to refer
        # to. A model would pick a vaccine of its own (asked about "dieser Impfung", it answered
        # about Mpox). Ask what is meant; nothing is sent.
        return AskResponse(answer=Text(template="assistant_needs_context"), citations=[])
    if PRODUCT_INFO.search(q):
        # Storage, cold chain, wrong or partial dose, expiry: the product information answers these,
        # not the plan; the model's general knowledge here was wrong ("25 °C für 72 Stunden").
        # The closest passages, to check, and the pointer; nothing is sent.
        out = _answer(_passages(_query(question), 3))
        out.summary_note = Text(template="assistant_see_product_info")
        return out
    # A question in French, English or Italian takes the German path (search, answer, checks)
    # and gets the same answer as in German; it is translated back at the end.
    # One budget for everything sent to the model (llm.BUDGET_S): the question's translation
    # (at most TO_GERMAN_MAX_S), the rounds, and BACK_RESERVE_S kept for the answer's translation.
    deadline = llm.now() + llm.BUDGET_S
    foreign = question_language(question) != "de"
    asked = _in_german(question, timeout=min(llm.TO_GERMAN_MAX_S, deadline - llm.now()))
    outgoing = req.outgoing_text
    if asked != question:
        outgoing = "\n".join([QUESTION + asked, *lines[1:]])
    # A follow-up that names no vaccine ("und bei Männern?") searches with the earlier questions.
    topic_text = asked if vaccines_in(asked) or not earlier else " ".join([asked, *earlier])
    # Rule questions may be sent too (background from the documents); the verdict itself
    # comes only from the rules in prepare, and a rule-like summary is dropped below.
    cites = _passages(_query(topic_text), 3)
    if llm.configured() == "openrouter":  # more context in round 1, so a second round is rarely needed
        cites = _passages(_query(topic_text), FIRST_K)
    if EMERGENCY.search(fold(question)):
        out = _answer(cites)
        out.summary_note = Text(template="assistant_emergency")
        return out
    res = llm.research(outgoing, cites, lambda terms: _passages(_query(terms), SEARCH_K),
                       budget=deadline - llm.now() - (llm.BACK_RESERVE_S if foreign else 0.0))
    if res is None:  # no model configured: the passages are the answer, as before
        return _answer(cites)
    out = _answer(res.passages)
    if res.failed:
        out.summary_note = Text(template="assistant_summary_unavailable")
    raw = (res.text or "").strip()
    if raw.startswith(llm.GENERAL):
        body = raw.removeprefix(llm.GENERAL).strip()
        if CITE.search(body):
            raw = body  # labelled general but cites passages: a documents answer, checked as one
        elif (cited := cite_from(body, res.passages)) is not None:
            raw = cited  # what the passages support gets its source; the rest is dropped below
        elif vaccines_in(topic_text):
            # About one of the eight vaccines and nothing the passages support: no general
            # knowledge (it may contradict the documents, "Covid: 4 Wochen" vs. 6 months).
            # "I don't know" with the closest passages, to check there.
            out.summary_note = Text(template="assistant_no_sourced_answer")
            return out
        else:
            # Nothing the passages support and no vaccine named (how a vaccine works): the
            # model's general knowledge, labelled, with its (low) agreement with the passages
            # found, which are shown for checking.
            return _general(body, question, res.model, res.passages, deadline)
    text, note = validate_summary(raw, res.passages), None
    text = without_brands(on_topic(text, res.passages, vaccines_in(topic_text), topic_text))
    german_text = text or ""
    if text and (lang := question_language(question)) != "de":
        # Checked in German (the documents' language), then translated; the translation must
        # match the checked German sentence by sentence, else the German is shown with a note.
        translated = llm.translate(text, lang, timeout=deadline - llm.now())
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
        german = CITE.sub(lambda m: f"[P{new_id[int(m.group(1))]}]", german_text)
        _score(out, german, lambda sentence: [out.citations[int(i) - 1] for i in CITE.findall(sentence)])
    return out


def support(sentence: str, passages: list[Citation]) -> int:
    """0-100: the share of a sentence's content words and numbers found in the passages.
    The same measure grounded() checks (it needs >= 60 % and every number)."""
    body = CITE.sub(" ", sentence)
    source = " ".join(c.quote for c in passages)
    words = re.findall(r"[a-z]+", fold(body))
    content = {w[:MIN_WORD] for w in words if len(w) >= MIN_WORD and w not in NUMBER_WORDS and w not in GERMAN}
    nums = _numbers(body)
    total = len(content) + len(nums)
    if not passages:
        return 0
    if not total:
        return 100
    return round(100 * (len(content & _stems(source)) + len(nums & _numbers(source))) / total)


def _score(out: AskResponse, german: str, sources) -> None:
    """Scores per sentence, measured on the checked German text; shown on the summary's
    sentences (a translation has the same sentences: translation_matches)."""
    g, shown = sentences(german), sentences(out.summary or "")
    if len(g) != len(shown):
        shown = g
    out.parts = [SummaryPart(text=t, score=support(x, sources(x))) for x, t in zip(g, shown)]
    out.score = min((p.score for p in out.parts), default=None)


def cite_from(text: str, passages: list[Citation]) -> str | None:
    """An uncited answer, sourced deterministically: each sentence gets the passages that
    support it on their own (grounded()); sentences no passage supports are dropped. None if
    no sentence is supported. The result goes through the usual checks."""
    out = []
    for sentence in sentences(text):
        ids = [i for i, c in enumerate(passages, 1) if grounded(sentence, [c])]
        if ids:
            body = sentence.rstrip()
            end = body[-1] if body[-1] in ".!?" else ""
            out.append(body.rstrip(".!?") + " " + "".join(f"[P{i}]" for i in ids[:2]) + end)
    return " ".join(out) or None


def mab_only(c: Citation) -> bool:
    """A passage on the infants' RSV antibodies that says nothing about adults or pregnancy."""
    q = fold(c.quote)
    return bool(RSV_MAB.search(q)) and not ADULTS.search(q)


def rsv_adults(question: str, vaccines: list) -> bool:
    """An RSV question that is not about infants or antibodies: about the vaccination (adults,
    pregnancy). The infants' monoclonal antibodies are another product, not "the RSV vaccine"."""
    return Vaccine.rsv in vaccines and not INFANTS.search(fold(question))


def on_topic(text: str | None, passages: list[Citation], vaccines: list, question: str = "") -> str | None:
    """A question about a vaccine is answered only from passages about it: a sentence keeps
    only its sources that name one of the vaccines the question names, and must still be
    supported by them; otherwise it is dropped ("2 months between doses" from a page on
    another vaccine is grounded, but wrong). A sentence about the infants' RSV antibodies is
    dropped from the answer to an RSV vaccination question (rsv_adults)."""
    if not text or not vaccines:
        return text
    pats = [re.compile(VACCINE_WORDS[v]) for v in vaccines]
    no_mab = rsv_adults(question, vaccines)
    keep = []
    for x in sentences(text):
        if no_mab and (RSV_MAB.search(fold(x)) or BABIES.search(fold(x))) and not ADULTS.search(fold(x)):
            continue  # about the infants only ("… in der Schwangerschaft, sofern das Kind kein mAB erhält" stays)
        ids = [int(i) for i in CITE.findall(x)]
        on = [i for i in ids if any(p.search(fold(passages[i - 1].quote)) for p in pats)
              and not (no_mab and mab_only(passages[i - 1]))]
        if not on:
            continue
        if on != ids:  # drop the off-topic sources; the sentence must still stand on the rest
            x = re.sub(r"(?:\s*\[P\d+\])+", lambda m, on=on: " " + "".join(f"[P{i}]" for i in on), x, count=1)
            x = re.sub(r"(?:\s*\[P\d+\])+(?=.*\[P)", "", x)  # only the first citation group stays
            if not grounded(x, [passages[i - 1] for i in on]):
                continue
        keep.append(x)
    return " ".join(keep) or None


def _general(text: str, question: str, model: str, passages: list[Citation] | None = None,
             deadline: float | None = None) -> AskResponse:
    """The documents had no answer: the model's general knowledge, labelled, not sourced. Still
    checked: short, no citations, no brands, no rule wording (may/due/covered stay with the
    rules). Each sentence is scored against the best passage found; those passages are shown."""
    text, reason = check_general(text)
    if not text:
        return _answer(passages or [])
    german, note = text, None
    passages = passages or []
    if (lang := question_language(question)) != "de":
        translated = llm.translate(text, lang, timeout=None if deadline is None else deadline - llm.now())
        if translated:  # the German has no citations: one in the translation is made up
            translated = CITE.sub("", translated)
        if translation_matches(text, translated):
            text = " ".join(translated.split())
        else:
            note = Text(template="assistant_summary_in_german")
    out = AskResponse(answer=Text(template="assistant_answer_general"), citations=passages,
                      summary=text, model=model, summary_source="general", summary_note=note)
    _score(out, german, lambda sentence: max(([c] for c in passages), key=lambda one: support(sentence, one), default=[]))
    return out


# Product names: a trademark sign, or a product the booklets commonly show.
BRAND = re.compile(r"[®™]|\b(shingrix|zostavax|boostrix|revaxis|encepur|fsme-immun|comirnaty|spikevax|"
                   r"nuvaxovid|abrysvo|arexvy|mresvia|prevenar|pneumovax|vaxneuvance|capvaxive|menveo|"
                   r"nimenrix|bexsero|trumenba|efluelda|vaxigrip|fluarix|influvac|fluad|engerix|twinrix)\b",
                   re.IGNORECASE)


_BRAND_WORD = BRAND.pattern.replace(r"[®™]|", "", 1)


def without_brands(text: str | None) -> str | None:
    """Vaccine level only (CLAUDE.md rule 6): product names a documents answer took from its
    passages are removed ("des Subunit-Impfstoffs (Shingrix®)" -> "des Subunit-Impfstoffs",
    "des RSV-Impfstoffs Abrysvo®" -> "des RSV-Impfstoffs", "Abrysvo® soll …" -> "Der Impfstoff
    soll …"); a sentence that still names a product is dropped rather than left broken. The
    quoted passages stay verbatim (rule 2)."""
    if not text:
        return text
    word = rf"(?:{_BRAND_WORD}|[\w-]+[®™])[®™]?"
    keep = []
    for x in sentences(text):
        x = re.sub(rf"\s*\(\s*{word}(?:\s*(?:,|/|und|oder|and|or|et|ou|e|o)\s*{word})*\s*\)", "", x, flags=re.I)
        x = re.sub(rf"\b((?:[\w-]*impfstoff|vaccin|vaccine|vaccino)\w*)\s+{word}", r"\1", x, flags=re.I)
        x = re.sub(rf"^{word}(?=\s)", "Der Impfstoff", x, flags=re.I)
        if BRAND.search(x):
            continue
        keep.append(re.sub(r"\s+([,.;:!?])", r"\1", re.sub(r"\s{2,}", " ", x)).strip())
    return " ".join(keep) or None


def check_general(text: str) -> tuple[str | None, str]:
    """(answer or None, reason) for a GENERAL answer. Reasons: ok, empty, no_answer, too_long,
    cited, brand, rule_like."""
    # Bracketed notes like "[allgemein bekanntes Wissen]" (not [Pn]): the label says that already.
    text = re.sub(r"\s*\[(?!P\d+\])[^\]]*\]", "", " ".join((text or "").split()))
    if not text:
        return None, "empty"
    if llm.NO_ANSWER in text:
        return None, "no_answer"
    if len(sentences(text)) > MAX_SENTENCES or len(text) > 600:
        return None, "too_long"
    if CITE.search(text):  # sources it was not given: made up
        return None, "cited"
    if BRAND.search(text):  # vaccine level only, never brands (CLAUDE.md rule 6)
        return None, "brand"
    if rule_topic(text):
        return None, "rule_like"
    return text, "ok"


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
MIN_WORDS = 4      # a shorter "sentence" is a fragment of a passage, not an answer
# A sentence that leans on the one before it ("Zudem …", "Dies gilt, um …"): kept only after
# that sentence; when the sentence before it was dropped it no longer says what it refers to.
LEANS_BACK = re.compile(r"^(zudem|ausserdem|außerdem|dies|diese[rsmn]?|dabei|daher|deshalb|deswegen|"
                        r"dazu|darum|ebenfalls|ferner|jedoch|allerdings|auch|hierbei|hierfur|hierfür)\b", re.I)
# Abbreviations whose period does not end a sentence (DE/FR/EN/IT documents and answers).
ABBREV = {"z", "b", "bzw", "vgl", "ca", "art", "abs", "bst", "lit", "nr", "s", "p", "dr", "ff", "etc",
          "e", "g", "i", "usw", "u", "a", "resp", "cf", "env", "ecc", "sig", "al", "m", "mm", "st", "max", "min"}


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
NUMBER_CONTEXT = 2      # content words a number's source sentence must share with the answer sentence


def _numbers(text: str) -> set[str]:
    words = re.findall(r"\d+(?:[.,]\d+)?|[a-z]+", fold(text))
    return {NUMBER_WORDS.get(w, w).replace(",", ".") for w in words
            if w[0].isdigit() or w in NUMBER_WORDS}


def _stems(text: str) -> set[str]:
    return {w[:MIN_WORD] for w in re.findall(r"[a-z]+", fold(text)) if len(w) >= MIN_WORD}


def grounded(sentence: str, passages: list[Citation]) -> bool:
    """Every number of the sentence occurs in its passages, and the sentence shares most of
    its content words with them (it is German, like the passages: llm.SYSTEM_PROMPT rule 4).
    Number words count as numbers ('zwei' = 2). A sentence without content words or numbers
    says nothing checkable: not grounded."""
    body = CITE.sub(" ", sentence)
    source = " ".join(c.quote for c in passages)
    if not _numbers(body) <= _numbers(source):
        return False
    words = re.findall(r"[a-z]+", fold(body))
    content = {w[:MIN_WORD] for w in words if len(w) >= MIN_WORD and w not in NUMBER_WORDS and w not in GERMAN}
    # Each number must stand in a source sentence about the same thing ("FSME alle 5 Jahre" is
    # not grounded by a "5" in another sentence of the passage): one that shares content words.
    need = min(NUMBER_CONTEXT, len(content))
    src_sentences = [x for c in passages for x in sentences(c.quote)]
    for n in _numbers(body):
        if not any(n in _numbers(x) and len(content & _stems(x)) >= need for x in src_sentences):
            return False
    if not content:  # nothing to check ("Ein Satz [P1]."): grounded only by a number it shares
        return bool(_numbers(body))
    return len(content & _stems(source)) / len(content) >= MIN_OVERLAP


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
        if not re.match(r"[A-ZÄÖÜÀ-Ý0-9«\"„]", sentence):  # starts mid-sentence: a broken split
            return None, "ungrounded"
        if len(re.findall(r"\w+", CITE.sub(" ", sentence))) < MIN_WORDS:  # 'Altersangaben“ [P1].'
            return None, "ungrounded"
        if not german(sentence):  # quoted from a French document: can't be checked as German
            return None, "ungrounded"
        if any(not 1 <= i <= len(passages) for i in ids):
            return None, "bad_id"
        if not grounded(sentence, [passages[i - 1] for i in ids]):
            return None, "ungrounded"
    if rule_topic(CITE.sub(" ", text)):
        return None, "rule_like"
    return parts, "ok"


def check_summary(text: str, passages: list[Citation]) -> tuple[str | None, str]:
    """(German summary or None, reason). Checked against the passages: citations, numbers,
    content words, rule wording. Reasons: ok, ok_partial (sentences that fail a check dropped,
    or past MAX_SENTENCES), no_answer, empty, too_long, uncited, bad_id, ungrounded, rule_like."""
    text = " ".join((text or "").split())
    if not text or llm.NO_ANSWER in text:
        return None, "no_answer" if text else "empty"
    # "[P3] Als …" -> "Als …": a citation goes at the end of its sentence (llm.SYSTEM_PROMPT)
    text = re.sub(r"(^|[.!?]\s+)(?:\[P\d+\]\s*)+(?=[^\s\[])", r"\1", text).strip()
    while (parts := sentences(text)) and LEANS_BACK.match(parts[0]):
        text = " ".join(parts[1:])  # "Dies gilt besonders …" as the first sentence
    parts, reason = _checked(text, passages)
    if parts:
        return text, "ok"
    whole = sentences(text)
    if reason == "empty" or any(_checked(x, passages)[1] == "bad_id" for x in whole):
        return None, reason  # a wrong passage id: the model went off-track, nothing is kept
    # Keep the sentences that each pass every check on their own (rule wording is dropped
    # sentence by sentence: may/due/covered stay with the rules), at most MAX_SENTENCES.
    ok = [bool(_checked(x, passages)[0]) for x in whole]
    kept = [x for n, x in enumerate(whole)
            if ok[n] and not (LEANS_BACK.match(x) and (n == 0 or not ok[n - 1]))][:MAX_SENTENCES]
    if kept:
        return " ".join(kept), "ok_partial"
    return None, reason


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
    "it": {"il", "lo", "gli", "della", "perche", "quale", "come", "sono", "puo", "non", "una", "che", "di",
           "per", "contro", "quanto", "dopo", "eta", "vaccino", "vaccinazione", "dura", "chi", "quando", "nel"},
    "en": {"the", "is", "are", "what", "why", "how", "which", "does", "can", "of", "for", "after"},
    "de": {"der", "die", "das", "ist", "wie", "warum", "welche", "wird", "werden", "und", "fur", "ab", "gilt"},
}


def german(sentence: str) -> bool:
    """No German function word but words of another language: not German ("La prise en charge…").
    German wins any tie: "des" is French and German."""
    words = set(re.findall(r"[a-z]+", fold(CITE.sub(" ", sentence))))
    return bool(words & LANG_WORDS["de"]) or not any(words & LANG_WORDS[x] for x in ("fr", "it", "en"))


def question_language(question: str) -> str:
    words = set(re.findall(r"[a-z]+", fold(question)))
    best = max(LANG_WORDS, key=lambda lang: len(words & LANG_WORDS[lang]))
    # German wins a tie: "Belegt die Quelle …" has French "quelle" and German "die".
    if len(words & LANG_WORDS[best]) <= len(words & LANG_WORDS["de"]):
        return "de"
    return best


def validate_summary(text: str, passages: list[Citation]) -> str | None:
    """The summary as shown, or None: see check_summary. Any doubt -> passages only."""
    return check_summary(text, passages)[0]
