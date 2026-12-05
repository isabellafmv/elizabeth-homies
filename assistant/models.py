"""Request/response shapes of the /assistant endpoints (docs/counter-assistant.md §4).

New endpoints only: nothing in contracts/models.py changes. The web app mirrors
these in web/src/api/assistant.ts.
"""
from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

from contracts.models import Citation, CoadminNote, PatientFacts, Text, Vaccine, VaccineAnswer


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    k: int = Field(default=5, ge=1, le=10)


class SearchResponse(BaseModel):
    passages: list[Citation]     # verbatim, with document, page, title, version


class KnownValues(BaseModel):
    """Values the session already holds, to be removed by exact match. Never sent anywhere."""
    names: list[str] = []
    dates: list[dt.date] = []
    lots: list[str] = []
    addresses: list[str] = []


class PrepareRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    canton: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")  # the pharmacy's
    facts: PatientFacts = PatientFacts()
    known: KnownValues = KnownValues()
    today: dt.date | None = None
    # The chat's earlier questions (newest last), as typed: for follow-ups ("und Covid?").
    # Kept by the UI only for this session; scrubbed like the question before anything leaves.
    previous: list[str] = Field(default=[], max_length=10)


class RedactionOut(BaseModel):
    kind: str                    # NAME, DATE, LOT, AHV, PHONE, EMAIL, NUMBER, ADDRESS, AGE
    start: int                   # position in outgoing_text
    end: int


class LayerOut(BaseModel):
    """One privacy layer of docs/counter-assistant.md §3.3, as applied to this question."""
    layer: int                   # 1 rules + patterns, 2 local detection model, 3 local rewrite
    name: str                    # "patterns", "gliner", "ollama"
    status: Literal["applied", "off", "unavailable"]
    hits: int = 0                # placeholders this layer added


class RiskRowOut(BaseModel):
    """One row of Impfplan Tabelle 5 (assistant/risk_table.yaml): a condition and the vaccinations
    the table says to consider for it. The condition is shown as `citation.quote`, verbatim."""
    id: str                      # row id, e.g. "chronic_liver"
    vaccines: list[str]          # table columns, vaccine level: influenza covid19 pneumococcal rsv
                                 # pertussis meningococcal herpes_zoster hepatitis_a hepatitis_b
    stage: list[str] = []        # of `vaccines`: marked "×*" (Krankheitsstadium beachten)
    citation: Citation           # the row's name on the page (D01 p.33/34)
    footnote: Citation | None = None   # e.g. "1) 12 Monate nach Lebertransplantation"


class PrepareResponse(BaseModel):
    route: Literal["rules", "model"]
    topic: str | None = None     # rule topic when route == "rules"
    vaccines: list[Vaccine] = []
    message: Text                # what to tell the pharmacist (template id)
    outgoing_text: str | None = None   # exactly what would leave the pharmacy (route == "model")
    redactions: list[RedactionOut] = []
    layers: list[LayerOut] = []
    token: str | None = None     # proves outgoing_text came from /prepare; None = Send blocked (fail closed)
    # route == "rules", topic == "coadministration": the rules' answer for the vaccines named
    # (every pair), or every pair a source names when fewer than two are named. Never a model.
    coadministration: list[CoadminNote] = []
    # route == "rules", other topics: the engine's answer for each vaccine named, for the
    # session's patient at this pharmacy (same as the result card). Never a model. Empty
    # when no vaccine is named or the pharmacy's canton is not set.
    answers: list[VaccineAnswer] = []
    # topic == "overview" with an age in the question ("eine 65-jährige Frau"): the example facts
    # `answers` were computed for (age, sex, no documented vaccinations), not the session's patient.
    # The UI evaluates the cards again with these and never writes an answer into the session.
    example_facts: PatientFacts | None = None
    # topic == "risk_table" (and "overview" when the question names a condition): the rows of
    # Impfplan Tabelle 5 the question names, from assistant/risk_table.yaml. Never a model.
    risk_rows: list[RiskRowOut] = []
    risk_sources: list[Citation] = []  # the table's title and its remarks (age and stage vary;
                                       # basic and complementary vaccinations apply too)


class AskRequest(BaseModel):
    outgoing_text: str = Field(min_length=1, max_length=2000)
    token: str


class SummaryPart(BaseModel):
    text: str                    # one sentence of the summary, as shown (with its [Pn])
    score: int                   # 0-100: share of its content words and numbers found in the
                                 # sources (its cited passages; for a general answer, the best
                                 # passage found). Computed, never the model's own estimate.


class AskResponse(BaseModel):
    answer: Text                 # template id: passages found / I don't know
    citations: list[Citation]    # the answer IS these verbatim passages
    summary: str | None = None   # model-written summary of `citations`, cites them as [P1]..[Pn]
                                 # (1-based, in order); validated in assistant/service.py; None = passages only
    model: str = "none"          # which model wrote `summary` ("none" = no summary shown)
    # "documents": every sentence cites a passage and was checked against it. "general": the
    # documents had no answer; the model's general knowledge, labelled as such, no sources.
    summary_source: Literal["documents", "general"] = "documents"
    parts: list[SummaryPart] = []      # the summary sentence by sentence, each with its score
    score: int | None = None           # the answer's agreement with the sources: its weakest sentence
    summary_note: Text | None = None   # e.g. 'assistant_summary_unavailable' when the model call failed
