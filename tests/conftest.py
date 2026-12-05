import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.config import GENERATED  # noqa: E402  (NAV_DATA_DIR: tests run against staging)
# Tests that need the (never committed) data pack are skipped, not failed, when
# data/generated is empty, so CI and fresh clones still run the rest.
NEEDS = {
    "test_golden.py": "cantons.json",
    "test_quotes.py": "sources.json",
    "test_cantons.py": "cantons.json",
    "test_assistant.py": "sources.json",
    "test_fixtures.py": "cantons.json",
    "test_llm.py": "sources.json",
}


def pytest_collection_modifyitems(config, items):
    for item in items:
        needed = NEEDS.get(item.path.name)
        if needed and not (GENERATED / needed).exists():
            item.add_marker(pytest.mark.skip(
                reason=f"{GENERATED}/{needed} missing: put the data pack in data/raw and run `make data`"))
