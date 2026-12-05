"""Layer 2: a LOCAL detection model for personal data the session doesn't know
(a spouse's or doctor's name, a street, a town, an employer).

docs/counter-assistant.md §3.3. Runs on this machine only: the model is loaded
from the local cache (`local_files_only`), never called over the network, so the
text it reads never leaves. Fetch it once with `python scripts/fetch_models.py`.

Configure with ASSISTANT_DETECTOR = none (default) | gliner.
If configured but not loadable, `DetectorUnavailable` is raised and the
assistant fails closed (preview shown, Send blocked).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache

GLINER_MODEL = os.environ.get("ASSISTANT_GLINER_MODEL", "urchade/gliner_multi_pii-v1")
THRESHOLD = float(os.environ.get("ASSISTANT_GLINER_THRESHOLD", "0.6"))  # 0.53 tagged "people over 75" as a person

# GLiNER label -> placeholder kind (same placeholders as layer 1)
LABELS = {
    "person": "NAME",
    "street address": "ADDRESS",
    "city": "PLACE",
    "organization": "ORG",
    "phone number": "PHONE",
    "email": "EMAIL",
    "date of birth": "DATE",
    "social security number": "AHV",
    "health insurance number": "NUMBER",
}
# Public bodies, documents and vaccine words a model may tag as organisations or
# names: not personal, and the question needs them.
KEEP = {
    "bag", "ekif", "pharmasuisse", "swissmedic", "okp", "klv", "kvg", "lamal", "aos", "who", "oms",
    "rsv", "vrs", "fsme", "tbe", "covid", "covid-19", "shingrix", "arexvy", "abrysvo", "pneumokokken",
    "herpes zoster", "zoster", "influenza", "grippe", "apotheke", "pharmacie", "farmacia",
}
PLACEHOLDER = re.compile(r"\[[A-Z]+(?: [^\]]*)?\]")


class DetectorUnavailable(RuntimeError):
    """A detector is configured but cannot run (not installed, model not downloaded)."""


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    kind: str


class GlinerDetector:
    name = "gliner"

    def __init__(self, model_id: str = GLINER_MODEL):
        try:
            from gliner import GLiNER  # optional dependency: pip install -e '.[pii]'
            self.model = GLiNER.from_pretrained(model_id, local_files_only=True)
        except Exception as e:  # not installed, not downloaded, broken cache
            raise DetectorUnavailable(f"gliner: {type(e).__name__}") from e

    def detect(self, text: str) -> list[Span]:
        out = []
        for e in self.model.predict_entities(text, list(LABELS), threshold=THRESHOLD):
            word = text[e["start"]:e["end"]].strip()
            if word.lower() in KEEP or len(word) < 2:
                continue
            out.append(Span(e["start"], e["end"], LABELS[e["label"]]))
        return out


def configured() -> str:
    return os.environ.get("ASSISTANT_DETECTOR", "none").strip().lower()


@lru_cache
def _load(name: str):
    if name == "gliner":
        return GlinerDetector()
    raise DetectorUnavailable(f"unknown detector {name!r}")


def detector():
    """The configured detector, or None when layer 2 is off. Raises DetectorUnavailable."""
    name = configured()
    return None if name in ("", "none", "off") else _load(name)


def apply(text: str, spans: list[Span]) -> tuple[str, int]:
    """Replace spans with [KIND], never touching existing placeholders. Returns (text, hits)."""
    taken = [(m.start(), m.end()) for m in PLACEHOLDER.finditer(text)]
    keep: list[Span] = []
    for s in sorted(spans, key=lambda s: (s.start, -(s.end - s.start))):
        if any(s.start < b and a < s.end for a, b in taken):
            continue
        if keep and s.start < keep[-1].end:
            continue
        keep.append(s)
    for s in reversed(keep):
        text = text[:s.start] + f"[{s.kind}]" + text[s.end:]
    return text, len(keep)
