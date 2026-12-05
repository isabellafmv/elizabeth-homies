"""Impfplan Tabelle 5 (D01 pp. 33-34) as a lookup: which vaccinations to consider per chronic
condition. "Welche Impfungen bei chronischer Lebererkrankung?" is answered from
assistant/risk_table.yaml, each row with its verbatim quote, never by a model: the PDF's
extracted text scatters the table's marks, so a model's answer could not be checked.

A general overview from the plan (the table's own words: "zu berücksichtigen"), not a decision
about this patient: age and stage vary (shown with every answer, D01 p.33).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from assistant.search import fold
from contracts.models import Citation

TABLE = Path(__file__).with_name("risk_table.yaml")
COLUMNS = ("influenza", "covid19", "pneumococcal", "rsv", "pertussis", "meningococcal",
           "herpes_zoster", "hepatitis_a", "hepatitis_b")

# "Welche Impfungen …", "Which vaccinations …": asks which vaccinations, not about a product
# ("Welche Vorgaben gelten für Lebendimpfstoffe bei Immunsuppression?" is not a table question).
WHICH = re.compile(r"\b(welche\w*|was fur|which|what|quel\w*|quali|quale)\b.*"
                   r"\b(impfung(en)?|impfschutz|impfempfehlung(en)?|vaccines?|vaccinations?|vaccins?|"
                   r"vaccini|vaccinazion[ei]|immuni[sz]ations?|shots?)\b|"
                   r"\bwas\b.*\bfur\s+impfung")


@dataclass(frozen=True)
class Row:
    id: str
    group: str
    vaccines: tuple[str, ...]
    stage: tuple[str, ...]         # "×*": Krankheitsstadium beachten
    citation: Citation
    footnote: Citation | None
    match: re.Pattern | None


@lru_cache
def _load() -> tuple[tuple[Row, ...], dict[str, re.Pattern], dict[str, Citation]]:
    data = yaml.safe_load(TABLE.read_text(encoding="utf-8"))
    cites = {k: Citation(**v) for k, v in data["citations"].items()}
    rows, groups = [], {}
    for g in data["groups"]:
        groups[g["id"]] = re.compile(g["match"])
        for r in g["rows"]:
            assert set(r["vaccines"]) <= set(COLUMNS) and set(r["stage"]) <= set(r["vaccines"]), r["id"]
            rows.append(Row(id=r["id"], group=g["id"], vaccines=tuple(r["vaccines"]), stage=tuple(r["stage"]),
                            citation=cites[r["id"]], footnote=cites.get(r.get("footnote", "")),
                            match=re.compile(r["match"]) if r.get("match") else None))
    return tuple(rows), groups, cites


def rows() -> tuple[Row, ...]:
    return _load()[0]


def citations() -> dict[str, Citation]:
    return _load()[2]


def rows_for(question: str) -> list[Row]:
    """The rows a question names, in the table's order: a row's own words ("COPD") pick that row,
    a group's words ("Lungenerkrankung") all rows of the group."""
    q = fold(question)
    table, groups, _ = _load()
    named = {r.id for r in table if r.match and r.match.search(q)}
    # A group's word counts only outside the words a named row already took: "Leberzirrhose" is
    # the cirrhosis row, not every liver row; "Leberzirrhose oder andere Lebererkrankung" is both.
    taken = [_word_span(q, m) for r in table if r.id in named for m in r.match.finditer(q)]
    whole = {g for g, pat in groups.items()
             if any(not any(a < e and s < b for a, b in taken) for s, e in (m.span() for m in pat.finditer(q)))}
    return [r for r in table if r.id in named or r.group in whole]


def _word_span(q: str, m: re.Match) -> tuple[int, int]:
    """A match widened to whole words ("zirrhose" in "leberzirrhose" -> the whole word)."""
    start, end = m.span()
    while start > 0 and q[start - 1].isalnum():
        start -= 1
    while end < len(q) and q[end].isalnum():
        end += 1
    return start, end


def asks_which(question: str) -> bool:
    return bool(WHICH.search(fold(question)))
