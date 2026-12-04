"""Choose the booklet reader by the READER env var: mock (default), hosted, local."""
from __future__ import annotations

import os

from reader.base import BookletReader


def get_reader(name: str | None = None) -> BookletReader:
    name = name or os.environ.get("READER", "mock")
    if name == "mock":
        from reader.adapters.mock import MockReader
        return MockReader(os.environ.get("READER_MOCK_BOOKLET", "B2_Rochat"))
    if name == "hosted":
        from reader.adapters.hosted import HostedReader
        return HostedReader()
    if name == "local":
        from reader.adapters.local import LocalReader
        return LocalReader()
    raise ValueError(f"Unknown READER {name!r}")
