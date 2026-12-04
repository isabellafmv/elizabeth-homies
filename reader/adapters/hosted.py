"""WP3: hosted vision model adapter (demo on the fictional booklets only).

Use a provider/region with zero data retention. Images are sent, read and
dropped: never written to disk or logs. Pick it with READER=hosted.
"""
from __future__ import annotations

from contracts.models import HistoryEntry


class HostedReader:
    def read(self, images: list[bytes]) -> list[HistoryEntry]:
        raise NotImplementedError("WP3: call the vision model, then reader.normalize")
