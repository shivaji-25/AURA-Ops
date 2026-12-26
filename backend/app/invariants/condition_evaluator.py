from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .base import ALLOWED_OPERATORS, InvariantCondition


@dataclass(frozen=True)
class ConditionOutcome:
    condition: InvariantCondition
    status: str  # "PASSED" | "FAILED" | "MISSING"
    observed_value: Any
    message: str


def _lookup_field(data: dict[str, Any], field_path: str) -> tuple[bool, Any]:
    """Safe dotted-key lookup without eval()/getattr() traversal."""
    cur: Any = data
    for part in field_path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False, None
    return True, cur


def _check_no_time_overlap(intervals: Any) -> tuple[bool, str]:
    if not isinstance(intervals, list):
        return False, "Expected list of (start, end, group_key) interval dicts."
    by_group: dict[str, list[tuple[str, str]]] = {}
    for item in intervals:
        if not isinstance(item, dict) or not {"start", "end"}.issubset(item.keys()):
            return False, "Malformed interval record."
        gk = str(item.get("group_key", "default"))
        by_group.setdefault(gk, []).append((str(item["start"]), str(item["end"])))
    for gk, items in by_group.items():
        items.sort(key=lambda x: x[0])
        for i in range(1, len(items)):
            if items[i][0] < items[i - 1][1]:
                return False, f"Overlap detected in {gk}: {items[i - 1]} vs {items[i]}"
    return True, f"Checked {len(intervals)} intervals across {len(by_group)} group(s) with no overlap."


def evaluate_condition(cond: InvariantCondition, data: dict[str, Any]) -> ConditionOutcome:
    """Evaluate a single declarative condition safely using ALLOWED_OPERATORS only."""
    if cond.operator not in ALLOWED_OPERATORS:
        raise ValueError(f"Disallowed operator '{cond.operator}'.")

    found, val = _lookup_field(data, cond.field_path)
    if not found:
        return ConditionOutcome(
            condition=cond,
            status="MISSING",
            observed_value=None,
            message=f"Required field '{cond.field_path}' is missing.",
        )

    expected = cond.expected_value
    if cond.compare_field is not None:
        c_found, c_val = _lookup_field(data, cond.compare_field)
        if not c_found:
            return ConditionOutcome(
                condition=cond,
                status="MISSING",
                observed_value=val,
                message=f"Comparison field '{cond.compare_field}' is missing.",
            )
        expected = c_val

    op = cond.operator
    if op == "exists":
        ok = found
        msg = f"{cond.field_path} exists={ok}"
    elif op == "not_null":
        ok = val is not None and val != ""
        msg = f"{cond.field_path} is {'present' if ok else 'null/empty'}"
    elif op in ("eq", "http_status_eq"):
        ok = val == expected
        msg = f"{cond.field_path}={val!r} (expected {expected!r})"
    elif op == "ne":
        ok = val != expected
        msg = f"{cond.field_path}={val!r} (expected != {expected!r})"
    elif op == "lt":
        ok = val is not None and expected is not None and val < expected
        msg = f"{cond.field_path}={val!r} < {expected!r} -> {ok}"
    elif op == "lte":
        ok = val is not None and expected is not None and val <= expected
        msg = f"{cond.field_path}={val!r} <= {expected!r} -> {ok}"
    elif op == "gt":
        ok = val is not None and expected is not None and val > expected
        msg = f"{cond.field_path}={val!r} > {expected!r} -> {ok}"
    elif op == "gte":
        ok = val is not None and expected is not None and val >= expected
        msg = f"{cond.field_path}={val!r} >= {expected!r} -> {ok}"
    elif op == "in_set":
        ok = isinstance(expected, (list, tuple, set, frozenset)) and val in expected
        msg = f"{cond.field_path}={val!r} in {expected!r} -> {ok}"
    elif op == "all_equal":
        if not isinstance(val, list):
            return ConditionOutcome(cond, "MISSING", val, f"{cond.field_path} is not a list.")
        ok = len(set(val)) <= 1
        msg = f"{cond.field_path} distinct_values={len(set(val))}"
    elif op == "unique_pairs":
        if not isinstance(val, list):
            return ConditionOutcome(cond, "MISSING", val, f"{cond.field_path} is not a list.")
        norm = [tuple(x) if isinstance(x, (list, tuple)) else (x,) for x in val]
        ok = len(norm) == len(set(norm))
        msg = f"{cond.field_path} total={len(norm)}, unique={len(set(norm))}"
    elif op == "no_time_overlap":
        ok, msg = _check_no_time_overlap(val)
    elif op == "matches_prefix_suffix":
        ok = isinstance(val, str) and isinstance(expected, str) and val.startswith(expected)
        msg = f"{cond.field_path} prefix match={ok}"
    else:  # pragma: no cover
        raise ValueError(f"Unhandled operator '{op}'.")

    return ConditionOutcome(
        condition=cond,
        status="PASSED" if ok else "FAILED",
        observed_value=val,
        message=msg,
    )
