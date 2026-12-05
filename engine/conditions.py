"""Tiny condition language with three-valued logic.

A condition is {fact: <name>, <op>: <value>}. Evaluation returns True, False or
None (= the fact is unknown). A list of conditions is an AND.

"unknown" may be named as a value: {fact: sex, in: [f, unknown]} is True for an
unknown sex instead of asking for it. Only a condition that names "unknown" sees it.
"""
from __future__ import annotations

from typing import Any

OPS = {
    "eq": lambda a, b: a == b,
    "ne": lambda a, b: a != b,
    "gte": lambda a, b: a >= b,
    "gt": lambda a, b: a > b,
    "lte": lambda a, b: a <= b,
    "lt": lambda a, b: a < b,
    "in": lambda a, b: a in b,
}


def _value(facts: dict[str, Any], name: str) -> Any:
    v = facts.get(name)
    return None if v in (None, "unknown") else v


def _names_unknown(target: Any) -> bool:
    return target == "unknown" or (isinstance(target, list) and "unknown" in target)


def check(cond: dict, facts: dict[str, Any]) -> bool | None:
    (op,) = [k for k in cond if k != "fact"]
    if facts.get(cond["fact"]) == "unknown" and _names_unknown(cond[op]):
        return OPS[op]("unknown", cond[op])
    v = _value(facts, cond["fact"])
    if v is None:
        return None
    return OPS[op](v, cond[op])


def check_all(conds: list[dict], facts: dict[str, Any]) -> tuple[bool | None, list[str]]:
    """AND over conditions. Returns (result, unknown fact names)."""
    unknown, result = [], True
    for c in conds:
        r = check(c, facts)
        if r is False:
            return False, []
        if r is None:
            unknown.append(c["fact"])
            result = None
    return result, unknown
