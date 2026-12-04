"""WP3: shared post-processing for every adapter. Deterministic, no model.

Starting points only; extend with the booklet ground truth:
- parse_date: booklet date formats ("3.4.15", "19/1/16", "15.10.2026")
- vaccine_for_product / vaccine_for_heading: products.yaml lookups
- TODO: page/content mismatch flag (COVID product on the influenza page),
  duplicate lot numbers, unreadable -> None + low confidence.
"""
from __future__ import annotations

import datetime as dt
import re
from functools import lru_cache
from pathlib import Path

import yaml

from contracts.models import Vaccine

_DATE = re.compile(r"^\s*(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{2}|\d{4})\s*$")


def parse_date(raw: str, today: dt.date | None = None) -> dt.date | None:
    """Day-first Swiss dates. Two-digit years are taken as the latest year not after today."""
    m = _DATE.match(raw or "")
    if not m:
        return None
    d, mo, y = (int(x) for x in m.groups())
    if y < 100:
        today = today or dt.date.today()
        y += 2000 if 2000 + y <= today.year else 1900
    try:
        return dt.date(y, mo, d)
    except ValueError:
        return None


@lru_cache
def _maps() -> dict:
    return yaml.safe_load((Path(__file__).parent / "products.yaml").read_text())


def vaccine_for_product(name: str) -> Vaccine | None:
    v = _maps()["products"].get((name or "").strip())
    return Vaccine(v) if v else None


def vaccine_for_heading(heading: str) -> Vaccine | None:
    v = _maps()["page_headings"].get((heading or "").strip())
    return Vaccine(v) if v else None
