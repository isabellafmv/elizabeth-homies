"""WP2: stateless API. No database, no patient data in logs.

Run: uvicorn api.main:app --reload
"""
from __future__ import annotations

from fastapi import FastAPI, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from api import service
from contracts.models import EvaluateRequest, EvaluateResponse, HistoryEntry
from engine.config import RULES_VERSION
from reader.registry import get_reader

app = FastAPI(title="Vaccine Navigator", version=RULES_VERSION)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def no_store(request: Request, call_next):
    """Answers contain patient facts: no browser or proxy may cache them (api/PRIVACY.md)."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health() -> dict:
    return {"ok": True, "rules_version": RULES_VERSION}


@app.post("/evaluate", response_model=EvaluateResponse)
def evaluate(req: EvaluateRequest) -> EvaluateResponse:
    return service.evaluate(req)


@app.post("/read-booklet", response_model=list[HistoryEntry])
async def read_booklet(pages: list[UploadFile]) -> list[HistoryEntry]:
    """WP3: booklet photos in, history out. Images stay in memory and are dropped
    when the request ends; the pharmacist confirms low-confidence rows in the UI."""
    images = [await p.read() for p in pages]
    try:
        return get_reader().read(images)
    finally:
        del images
