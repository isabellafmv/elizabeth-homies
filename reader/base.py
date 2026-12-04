"""WP3: booklet reader interface. Images are processed in memory and dropped.

Adapters: adapters/hosted.py (vision model API, for the demo with fictional data)
and adapters/local.py (small open OCR model, proof that a pharmacy can self-host).
Both return the same thing, so the rest of the app doesn't care which one ran.
"""
from __future__ import annotations

from typing import Protocol

from contracts.models import HistoryEntry


class BookletReader(Protocol):
    def read(self, images: list[bytes]) -> list[HistoryEntry]:
        """One entry per row found. Unreadable fields stay None with low confidence:
        never guess. Fill raw_text so the confirm screen can show what was seen."""
        ...
