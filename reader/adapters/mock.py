"""Ground-truth adapter: returns a hand transcription instead of reading the image.

Lets WP2 and WP4 build the scan -> confirm -> decide flow before a model exists,
and is the reference WP3 measures field accuracy against.
Pick it with READER=mock (the default). Ground truth lives in reader/ground_truth/.
"""
from __future__ import annotations

from pathlib import Path

import yaml

from contracts.models import BookletRead, HistoryEntry

GROUND_TRUTH = Path(__file__).resolve().parents[1] / "ground_truth"


class MockReader:
    def __init__(self, booklet: str = "B2_Rochat"):
        self.booklet = booklet

    def read(self, images: list[bytes]) -> BookletRead:
        data = yaml.safe_load((GROUND_TRUTH / f"{self.booklet}.yaml").read_text())
        return BookletRead(person=None, entries=[HistoryEntry(**e) for e in data["entries"]])
