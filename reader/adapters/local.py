"""WP3: Dominik's local booklet reader (Dominik/booklet_reader: Ollama + qwen3-vl).
Nothing leaves the machine: photos go only to Ollama at OLLAMA_URL. Pick it with READER=local.

Needs Ollama running with `qwen3-vl:8b-instruct` and the reader's packages
(`pip install -e '.[reader-local]'`). Setup and timings: Dominik/booklet_reader/README.md.
Slow: about 20-60 s per photo.
"""
from __future__ import annotations

import os
import sys

from contracts.models import BookletRead
from reader.booklet_map import READER_DIR, to_read


def _extract():
    """Dominik's modules are top level (extract, schema, dates, lookup): import them lazily,
    so the app starts without opencv/httpx when another reader is used."""
    if str(READER_DIR) not in sys.path:
        sys.path.insert(0, str(READER_DIR))
    from extract import extract  # noqa: PLC0415
    return extract


class LocalReader:
    def __init__(self) -> None:
        # The reader defaults to the Docker host name; the API runs natively.
        os.environ.setdefault("OLLAMA_URL", "http://localhost:11434")
        self._extract = _extract()

    def read(self, images: list[bytes]) -> BookletRead:
        booklet = self._extract(images, "upload")   # in memory; writes and logs no patient data
        return to_read(booklet.model_dump(mode="json"))
