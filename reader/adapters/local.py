"""WP3: small local OCR / vision-language model (proof that a pharmacy can self-host).
Pick it with READER=local."""
from __future__ import annotations

from contracts.models import HistoryEntry


class LocalReader:
    def read(self, images: list[bytes]) -> list[HistoryEntry]:
        raise NotImplementedError("WP3: barcode decode + small OCR model, then reader.normalize")
