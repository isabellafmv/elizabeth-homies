"""Every citation in every rule file must appear verbatim on the cited page.
This is what lets us say 'every answer has a receipt'."""
from pathlib import Path

import pytest
import yaml

from contracts.models import Citation
from engine.config import RULES_DIR
from sources.store import quote_found

# The rule files, and the assistant's Impfplan Tabelle 5 (assistant/risk_table.yaml): same format.
FILES = sorted(Path(RULES_DIR).glob("*.yaml")) + [Path(__file__).parents[1] / "assistant" / "risk_table.yaml"]
CITES = [
    (f.name, cid, c)
    for f in FILES
    for cid, c in (yaml.safe_load(f.read_text()).get("citations") or {}).items()
]


@pytest.mark.parametrize("file,cid,c", CITES, ids=[f"{f}:{i}" for f, i, _ in CITES])
def test_quote_exists_on_page(file, cid, c):
    assert quote_found(Citation(**c)), f"{file}:{cid} quote not found on {c['doc_id']} p.{c['page']}"
