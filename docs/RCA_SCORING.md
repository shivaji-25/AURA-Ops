# AURA-Ops — RCA Candidate Ranking Formulation (`RCA_SCORING.md`)

> **Last Updated:** 2026-12-24  
> **Module:** `backend/app/rca/ranking_engine.py` (`ranker-v1.0`)

---

## 1. Mathematical Formulation

For each candidate root cause $c$, the deterministic heuristic score is:

$$\text{raw\_score}(c) = w_s \cdot S(c) - w_k \cdot K(c) + w_d \cdot D(c) + w_t \cdot T(c)$$

$$\text{evidence\_coverage}(c) = \frac{|\text{Required}(c) \cap \text{Available}(c)|}{|\text{Required}(c)|}$$

Where:
- $S(c)$: sum of reliability weights across unique `SUPPORTING` evidence items (`TRACE=1.0`, `METRIC=0.9`, `LOG=0.85`, `ANOMALY=0.8`).
- $K(c)$: sum of reliability weights across unique `CONTRADICTING` evidence items (same reliability weights).
- $D(c)$: dependency proximity bonus (`1.0` if candidate service is the symptom service, else `1 / (1 + hop_distance)`).
- $T(c)$: mean temporal relevance of supporting evidence (`1.0` inside incident window, `0.0` if none).

### Initial Research Assumption Weights (Not Experimentally Calibrated)

| Parameter | Default | Role |
| :--- | :---: | :--- |
| $w_s$ (`supporting`) | `1.0` | Rewards corroborated multi-modal evidence |
| $w_k$ (`contradicting`) | `0.7` | Penalizes candidates contradicted by healthy telemetry |
| $w_d$ (`dependency_proximity`) | `0.5` | Slight prior toward nearer services |
| $w_t$ (`temporal_relevance`) | `0.3` | Rewards evidence observed during the incident |

---

## 2. Edge-Case Handling

- **Zero supporting evidence:** Returns `analysis_status = "INSUFFICIENT_EVIDENCE"` with `UNKNOWN_CAUSE` ranked `#1`.
- **Tied candidates:** Ranked identically (`is_tied=True`), sorted deterministically by `(-raw_score, -evidence_coverage, cause_category, service_name)`.
- **Strict claim separation:** `raw_score` is **never** presented as a probability (`probability = NULL` until Phase 7) and `causal_status` is strictly `"CORRELATED"`.
