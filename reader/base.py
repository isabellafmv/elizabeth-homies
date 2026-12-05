"""WP3: booklet reader interface. Images are processed in memory and dropped.

Adapters: adapters/local.py (Dominik's local vision reader, Ollama: a pharmacy can
self-host it), adapters/samples.py (that reader's recorded outputs, no model),
adapters/mock.py (hand transcription) and adapters/hosted.py (TODO).
All return the same thing, so the rest of the app doesn't care which one ran.
"""
from __future__ import annotations

from typing import Protocol

from contracts.models import BookletRead


class BookletReader(Protocol):
    def read(self, images: list[bytes]) -> BookletRead:
        """Photos in upload order, personal-data spread first. One entry per row found;
        unreadable fields stay None with low confidence or a flag: never guess. Fill
        raw_text so the confirm screen can show what was seen. Raise on failure: never
        return a partial read as complete."""
        ...
