"""WP2: stateless API. No database, no patient data in logs.

One process: the API lives under /api; if the web app was built (web/dist), it
is served at /. Stateless: the rules and data (data/generated) are read once and
cached, the document search index is built at startup. After
`scripts/update_data.py --promote` (or --rollback), restart the process to load the
new data; /api/health shows which data_version is live. No reload endpoint. Run:
    (cd web && npm run build) && uvicorn api.main:app      # http://localhost:8000
Dev with hot reload: `uvicorn api.main:app --reload` plus `cd web && npm run dev`
(Vite proxies /api to :8000, so the browser stays same-origin).
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from api import service
from api.assistant import router as assistant_router
from assistant.service import warm as warm_assistant
from assistant.service import warm_search
from contracts.models import BookletRead, EvaluateRequest, EvaluateResponse
from engine.config import ROOT, RULES_VERSION
from reader.registry import get_reader
from sources.store import data_version

WEB_DIST = Path(os.environ.get("WEB_DIST", ROOT / "web" / "dist"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    warm_search()     # builds the document search index now, so the first question is fast
    warm_assistant()  # loads the local detection model if ASSISTANT_DETECTOR is set
    yield


app = FastAPI(title="Vaccine Navigator", version=RULES_VERSION, lifespan=lifespan)

# Both ways of running are same-origin (one process, or the Vite proxy), so no CORS
# by default. A separately hosted UI can be allowed explicitly:
# CORS_ORIGINS=https://ui.example.org,http://localhost:4173
if origins := [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def no_store(request: Request, call_next):
    """Answers contain patient facts: no browser or proxy may cache them (api/PRIVACY.md)."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


api = APIRouter(prefix="/api")


def pharmacy() -> dict | None:
    """The pharmacy this installation belongs to, set once when it is installed:
    PHARMACY_CANTON=NE PHARMACY_NAME="Apotheke am See". Pharmacy data, never patient
    data; nothing is stored. The UI may change both for the session (until reload)."""
    canton = os.environ.get("PHARMACY_CANTON", "").strip().upper()
    if not canton:
        return None
    return {"canton": canton, "name": os.environ.get("PHARMACY_NAME", "").strip()[:60]}


@api.get("/health")
def health() -> dict:
    return {"ok": True, "rules_version": RULES_VERSION, "data_version": data_version(), "pharmacy": pharmacy()}


@api.post("/evaluate", response_model=EvaluateResponse)
def evaluate(req: EvaluateRequest) -> EvaluateResponse:
    return service.evaluate(req)


@api.post("/read-booklet", response_model=BookletRead)
async def read_booklet(pages: list[UploadFile]) -> BookletRead:
    """WP3: booklet photos in (upload order, personal-data spread first), birth date,
    sex and history out. Images stay in memory and are dropped when the request ends;
    the pharmacist confirms flagged and low-confidence rows in the UI.
    A failed read is an error, never a partial result: the UI asks to enter by hand."""
    images = [await p.read() for p in pages]
    try:
        # The local reader takes about 20-60 s per photo: keep the event loop free.
        return await run_in_threadpool(lambda: get_reader().read(images))
    except Exception as exc:  # reader down or unreadable file; no patient data in the answer
        raise HTTPException(status_code=502, detail="read_failed") from exc
    finally:
        del images


api.include_router(assistant_router)  # /api/assistant/*
app.include_router(api)

# The built web app, last, so every /api route and /docs wins over it.
if (WEB_DIST / "index.html").exists():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
