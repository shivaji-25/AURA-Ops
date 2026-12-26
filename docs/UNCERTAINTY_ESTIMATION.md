# AURA-Ops — Uncertainty Estimation (`UNCERTAINTY_ESTIMATION.md`)

> **Last Updated:** 2026-12-24  
> **Modules:** `backend/app/diagnostics/belief_estimator.py`, `entropy.py`

---

## 1. Incident 10 Score Tie Investigation (Phase 6 → Phase 7 Motivation)

Direct inspection of `aura_ops.root_cause_candidates` for Incident `10` (`catalog-service`) showed that all 5 tied `#1` candidates (`raw_score = 0.5000`) had `supporting=0.0`, `contradicting=0.0`, `temporal=0.0`, and **`dependency_component = 0.50`** (`w_dependency * 1.0` solely because `hop_distance=0`). Meanwhile, `EXCESSIVE_LOAD:catalog-service` had `supporting=0.8`, `contradicting=-1.26`, `temporal=0.3`, `dependency=0.5` → `0.3400` (`#6`). Phase 6 `ranker-v1.0` is preserved as a baseline, and Phase 7 explicitly quantifies this ambiguity via entropy.

---

## 2. Shannon Entropy Formulation

$$H(C \mid E) = -\sum_{i=1}^{n} p_i \log_2 p_i, \qquad H_{\text{normalized}} = \frac{H(C \mid E)}{\log_2 n}$$

- Zero-probability terms follow $0 \log_2 0 = 0$.
- Verified identities: `[1, 0] → 0 bits`, `[0.5, 0.5] → 1 bit`, 4 equal → `2 bits`, 5 equal → `2.321928 bits`.
- Single candidate (`n=1`) returns `H=0`, `H_normalized=0` and stops with `SINGLE_CANDIDATE_REMAINING_UNVERIFIED` (never treated as a verified cause!).
