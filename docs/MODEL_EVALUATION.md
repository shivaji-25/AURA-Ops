# AURA-Ops — Model Evaluation Framework (`MODEL_EVALUATION.md`)

> **Last Updated:** 2026-12-24  
> **Module:** `backend/app/detection/scoring.py`  
> **Important Notice:** **No production precision, recall, or F1-score claims are made in Phase 5.** Full labeled evaluation against controlled fault injection is deferred to **Phase 11 & Phase 12**.

---

## 1. Implemented Evaluation Metrics (`evaluate_predictions`)

| Metric | Formula | Zero-Denominator Handling |
| :--- | :--- | :--- |
| **Precision** | $\text{TP} / (\text{TP} + \text{FP})$ | Returns `None` |
| **Recall** | $\text{TP} / (\text{TP} + \text{FN})$ | Returns `None` |
| **F1-Score** | $2 \cdot \frac{\text{P} \cdot \text{R}}{\text{P} + \text{R}}$ | Returns `None` |
| **False-Positive Rate** | $\text{FP} / (\text{FP} + \text{TN})$ | Returns `None` |
| **Execution Time** | `time_callable_ms(fn)` (`perf_counter`) | Milliseconds |

---

## 2. Reproducibility & Anti-Leakage Protocol

1. **Chronological Splits:** Training windows strictly precede evaluation windows (never random-shuffled).
2. **Self-Exclusion:** Rolling Z-score excludes the current observation $x_t$ from its own baseline $\mu, \sigma$.
3. **Deterministic Seeds:** Isolation Forest uses explicit `random_state=42` (`n_jobs=1`).
4. **Independent Outputs:** Static threshold, Rolling Z-score, Isolation Forest, and combined policy results are preserved separately alongside detector disagreements for ablation comparisons.
5. **Ground Truth Requirements (Phase 11/12):** Controlled fault-injection manifests must label `[fault_start_utc, fault_end_utc]`, affected service, and fault class before computing benchmark F1-scores.
