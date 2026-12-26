from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class DatasetQualityReport:
    path: str
    sha256: str
    total_records: int
    valid_for_rca_evaluation: bool
    duplicate_experiment_ids: list[str] = field(default_factory=list)
    missing_required_fields: list[str] = field(default_factory=list)
    invalid_timestamps: list[str] = field(default_factory=list)
    invalid_predicted_labels: list[str] = field(default_factory=list)
    missing_evidence_refs: list[str] = field(default_factory=list)
    leakage_warnings: list[str] = field(default_factory=list)
    execution_modes: dict[str, int] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)


_REQUIRED_PHASE12D_KEYS = (
    "run_id",
    "experiment_id",
    "scenario_id",
    "execution_mode",
    "random_seed",
    "timestamp_utc",
    "target_service",
    "ground_truth_fault",
    "ground_truth_service",
    "configuration_version",
)


def validate_experiment_json_file(
    path: Path,
    *,
    validity_notice_path: Path | None = None,
) -> DatasetQualityReport:
    """Audit an immutable experiment JSON dataset without modifying it."""
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    records: list[dict[str, Any]] = json.loads(raw.decode("utf-8"))

    seen_ids: set[str] = set()
    dups: list[str] = []
    missing_fields: list[str] = []
    bad_ts: list[str] = []
    bad_pred: list[str] = []
    missing_ev: list[str] = []
    leakage: list[str] = []
    modes: dict[str, int] = {}
    issues: list[str] = []
    valid_for_rca = True

    if validity_notice_path is not None and validity_notice_path.exists():
        notice = json.loads(validity_notice_path.read_text(encoding="utf-8"))
        if notice.get("valid_for_rca_evaluation") is False or "INVALID" in str(notice.get("status", "")).upper():
            valid_for_rca = False
            issues.append(f"Excluded by validity notice: {validity_notice_path.name}")

    is_legacy = path.name.startswith("RUN-A6592069")
    if is_legacy:
        valid_for_rca = False
        issues.append("Historical Phase 11 RUN-A6592069 excluded from RCA accuracy calculations.")

    for row in records:
        exp_id = str(row.get("experiment_id", ""))
        if exp_id in seen_ids:
            dups.append(exp_id)
        seen_ids.add(exp_id)

        mode = str(row.get("execution_mode") or row.get("classification") or "UNKNOWN")
        modes[mode] = modes.get(mode, 0) + 1

        if not is_legacy:
            for k in _REQUIRED_PHASE12D_KEYS:
                if k not in row or row[k] in (None, ""):
                    missing_fields.append(f"{exp_id}:{k}")

        ts = str(row.get("timestamp_utc") or row.get("started_at_utc") or "")
        try:
            datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            bad_ts.append(f"{exp_id}:{ts}")

        pred = row.get("predicted_root_cause")
        if pred is not None and (not isinstance(pred, str) or len(pred.strip()) == 0):
            bad_pred.append(exp_id)

        if not is_legacy and row.get("execution_mode") != "SIMULATED":
            refs = row.get("evidence_references") or []
            if not refs:
                missing_ev.append(exp_id)

        # Heuristic leakage indicator: historical runner wrote hardcoded rank=1 on F12
        if is_legacy and row.get("rca_ground_truth_rank") == 1:
            leakage.append(f"{exp_id}:legacy_hardcoded_rank_1")

    if dups:
        issues.append(f"Duplicate experiment_ids: {dups}")
    if missing_fields:
        issues.append(f"Missing required fields: {len(missing_fields)}")
    if bad_ts:
        issues.append(f"Invalid timestamps: {bad_ts}")
    if leakage:
        issues.append(f"Hardcoded/leakage warnings: {leakage}")

    return DatasetQualityReport(
        path=str(path),
        sha256=sha,
        total_records=len(records),
        valid_for_rca_evaluation=valid_for_rca,
        duplicate_experiment_ids=dups,
        missing_required_fields=missing_fields,
        invalid_timestamps=bad_ts,
        invalid_predicted_labels=bad_pred,
        missing_evidence_refs=missing_ev,
        leakage_warnings=leakage,
        execution_modes=modes,
        issues=issues,
    )
