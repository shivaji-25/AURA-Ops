from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Mapping

from backend.app.diagnostics.outcome_model import OutcomeLikelihoodModel
from backend.app.diagnostics.probe_registry import ProbeRegistry

OUTCOME_LABELS: tuple[str, ...] = ("NORMAL", "ELEVATED", "CRITICAL", "INCONCLUSIVE")

CANDIDATE_CAUSES: tuple[str, ...] = (
    "SERVICE_UNAVAILABLE:booking-service",
    "DOWNSTREAM_LATENCY:booking-service",
    "NETWORK_DELAY:booking-service",
    "APP_EXCEPTION:booking-service",
    "DB_POOL_EXHAUSTION:booking-service",
    "CPU_SATURATION:booking-service",
    "MEMORY_PRESSURE:booking-service",
)


@dataclass(frozen=True)
class NonCircularTrial:
    trial_id: str
    split: str  # "calib" | "test"
    workload_pattern: str  # "NORMAL" | "RUSH" | "ADMIN_MIX"
    severity: str  # "MILD" | "MODERATE" | "SEVERE"
    ground_truth_cause: str
    prior_scores: dict[str, float]
    outcomes_by_probe: dict[str, str]
    shifted_probe_costs: dict[str, float]
    missing_probes: tuple[str, ...]
    unexpected_flip_count: int


def _sample_categorical(rng: random.Random, dist: Mapping[str, float]) -> str:
    r = rng.random()
    acc = 0.0
    for k, v in dist.items():
        acc += float(v)
        if r <= acc:
            return k
    return list(dist.keys())[-1]


def _world_mismatched_distribution(
    expert_lm: OutcomeLikelihoodModel,
    probe_code: str,
    cause_code: str,
    *,
    severity: str,
    workload_pattern: str,
) -> dict[str, float]:
    """Independent world-generation distribution DELIBERATELY mismatched from EXPERT_PRIOR!

    Fixes Phase 12A circularity by introducing:
    - Severity attenuation (MILD faults emit weaker CRITICAL rates)
    - Workload-driven false ELEVATED noise (RUSH spikes latency/CPU signals)
    - Dirichlet-like prior mis-specification shrinkage toward uniform
    - Non-zero cross-category spillover
    """
    base = expert_lm.get_likelihoods(probe_code, cause_code) or {
        "NORMAL": 0.5, "ELEVATED": 0.25, "CRITICAL": 0.15, "INCONCLUSIVE": 0.10,
    }
    sev_alpha = {"MILD": 0.52, "MODERATE": 0.72, "SEVERE": 0.85}[severity]
    uniform = {o: 0.25 for o in OUTCOME_LABELS}
    mixed = {o: sev_alpha * base[o] + (1.0 - sev_alpha) * uniform[o] for o in OUTCOME_LABELS}

    # Workload-induced false ELEVATED noise
    if workload_pattern == "RUSH" and probe_code in ("probe_jvm_resources", "probe_hikari_pool", "probe_detailed_traces"):
        shift = min(0.18, mixed["NORMAL"] * 0.5)
        mixed["NORMAL"] -= shift
        mixed["ELEVATED"] += shift
    elif workload_pattern == "ADMIN_MIX" and probe_code == "probe_detailed_traces":
        shift = min(0.15, mixed["NORMAL"] * 0.4)
        mixed["NORMAL"] -= shift
        mixed["ELEVATED"] += shift

    # Specific deliberate model mis-specification on probe_service_health (not magically 85% critical!)
    if probe_code == "probe_service_health" and cause_code.startswith("SERVICE_UNAVAILABLE"):
        mixed["CRITICAL"] *= 0.78
        mixed["INCONCLUSIVE"] += 0.12
        mixed["ELEVATED"] += 0.06

    total = sum(max(0.001, v) for v in mixed.values())
    return {o: max(0.001, mixed[o]) / total for o in OUTCOME_LABELS}


def generate_split_trials(
    *,
    split: str,
    n_trials: int,
    seed: int,
    missing_prob: float = 0.08,
    unexpected_flip_prob: float = 0.14,
) -> list[NonCircularTrial]:
    """Generate independent non-circular trials with shifted world dynamics & costs."""
    rng = random.Random(seed)
    expert_lm = OutcomeLikelihoodModel()
    probes = ProbeRegistry().list_all()
    workloads = ("NORMAL", "RUSH", "ADMIN_MIX")
    severities = ("MILD", "MODERATE", "SEVERE")
    trials: list[NonCircularTrial] = []

    for i in range(n_trials):
        wl = workloads[i % len(workloads)]
        sev = severities[(i // 2 + (1 if split == "test" else 0)) % len(severities)]
        gt = rng.choice(CANDIDATE_CAUSES)

        # Slightly misleading prior scores (true cause NOT privileged!)
        prior_scores = {c: round(0.5 + rng.uniform(-0.18, 0.18), 4) for c in CANDIDATE_CAUSES}
        outcomes: dict[str, str] = {}
        missing: list[str] = []
        flips = 0
        shifted_costs: dict[str, float] = {}

        for p in probes:
            # Perturb true execution cost relative to ordinal estimated_cost
            jitter = rng.uniform(0.75, 1.35)
            shifted_costs[p.probe_code] = round(p.estimated_cost * jitter, 4)
            if rng.random() < missing_prob:
                outcomes[p.probe_code] = "INCONCLUSIVE"
                missing.append(p.probe_code)
                continue
            dist = _world_mismatched_distribution(
                expert_lm, p.probe_code, gt, severity=sev, workload_pattern=wl
            )
            obs = _sample_categorical(rng, dist)
            if rng.random() < unexpected_flip_prob:
                obs = rng.choice([o for o in OUTCOME_LABELS if o != obs])
                flips += 1
            outcomes[p.probe_code] = obs

        trials.append(
            NonCircularTrial(
                trial_id=f"{split.upper()}-{seed}-{i:03d}",
                split=split,
                workload_pattern=wl,
                severity=sev,
                ground_truth_cause=gt,
                prior_scores=prior_scores,
                outcomes_by_probe=outcomes,
                shifted_probe_costs=shifted_costs,
                missing_probes=tuple(missing),
                unexpected_flip_count=flips,
            )
        )
    return trials


def learn_empirical_likelihoods(
    calib_trials: list[NonCircularTrial],
    *,
    laplace_alpha: float = 1.0,
) -> OutcomeLikelihoodModel:
    """Estimate empirical P(outcome | cause, probe) strictly from `calib` split with Laplace smoothing."""
    probes = ProbeRegistry().list_all()
    counts: dict[str, dict[str, dict[str, float]]] = {}
    for p in probes:
        counts[p.probe_code] = {}
        for c in CANDIDATE_CAUSES:
            cat = c.split(":", 1)[0]
            counts[p.probe_code][cat] = {o: laplace_alpha for o in OUTCOME_LABELS}
        counts[p.probe_code]["DEFAULT"] = {o: laplace_alpha for o in OUTCOME_LABELS}

    for tr in calib_trials:
        cat = tr.ground_truth_cause.split(":", 1)[0]
        for p_code, obs in tr.outcomes_by_probe.items():
            if obs not in OUTCOME_LABELS:
                continue
            counts[p_code][cat][obs] += 1.0
            counts[p_code]["DEFAULT"][obs] += 1.0

    tables: dict[str, dict[str, dict[str, float]]] = {}
    for p_code, by_cat in counts.items():
        tables[p_code] = {}
        for cat, dist in by_cat.items():
            tot = sum(dist.values())
            tables[p_code][cat] = {o: round(v / tot, 8) for o, v in dist.items()}
            # Fix exact sum=1.0 on last key
            diff = 1.0 - sum(tables[p_code][cat].values())
            tables[p_code][cat][OUTCOME_LABELS[-1]] += diff

    return OutcomeLikelihoodModel(
        version="likelihood-empirical-calib-v1.0",
        provenance="EMPIRICALLY_ESTIMATED_SYNTHETIC_CALIB",
        tables=tables,
    )
