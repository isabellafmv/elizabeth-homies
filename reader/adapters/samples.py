"""Recorded outputs of the local reader (Dominik/booklet_reader/samples/outputs/<id>.json,
fictional booklets), mapped exactly like a live read. Shows the real reader's output,
uncertainty included, in the UI without Ollama. Ignores the uploaded images.
Pick it with READER=samples, the booklet with READER_SAMPLE (B1-B5, X1-X6; default B2).
"""
from __future__ import annotations

import json

from contracts.models import BookletRead
from reader.booklet_map import READER_DIR, to_read

SAMPLES = READER_DIR / "samples" / "outputs"


class SamplesReader:
    def __init__(self, sample: str = "B2"):
        self.path = SAMPLES / f"{sample}.json"
        if not self.path.is_file():
            raise ValueError(f"No reader sample {sample!r} in {SAMPLES}")

    def read(self, images: list[bytes]) -> BookletRead:
        return to_read(json.loads(self.path.read_text(encoding="utf-8")))
