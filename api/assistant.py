"""WP2: /assistant endpoints (docs/counter-assistant.md). Stateless: nothing is
stored or logged; the question and its scrubbed form live only in this request."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from assistant import service
from assistant.models import (
    AskRequest, AskResponse, PrepareRequest, PrepareResponse, SearchRequest, SearchResponse,
)

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.post("/search", response_model=SearchResponse)
def search(req: SearchRequest) -> SearchResponse:
    """Verbatim passages from the public documents, with document, page and version."""
    return service.search(req)


@router.post("/prepare", response_model=PrepareResponse)
def prepare(req: PrepareRequest) -> PrepareResponse:
    """Route the question; scrub and coarsen it. Sends nothing."""
    return service.prepare(req)


@router.post("/ask", response_model=AskResponse)
def ask(req: AskRequest) -> AskResponse:
    """Only text produced by /prepare, unchanged, is accepted."""
    try:
        return service.ask(req)
    except service.NotPrepared:
        raise HTTPException(status_code=400, detail="outgoing_text was not produced by /assistant/prepare")
