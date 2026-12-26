# AURA-Ops — Expected Information Gain (`INFORMATION_GAIN.md`)

> **Last Updated:** 2026-12-24  
> **Modules:** `outcome_model.py`, `information_gain.py`, `belief_updater.py`, `probe_selector.py`

---

## 1. Formulation

1. Predictive outcome probability: $P(o \mid E, q) = \sum_c P(o \mid c, E, q)\,P(c \mid E)$
2. Bayesian posterior: $P(c \mid E, q, o) = \dfrac{P(o \mid c, E, q)\,P(c \mid E)}{P(o \mid E, q)}$
3. Expected posterior entropy: $\mathbb{E}[H] = \sum_o P(o \mid E, q)\,H(C \mid E, q, o)$
4. Expected Information Gain: $IG(q) = H(C \mid E) - \mathbb{E}[H]$
5. Probe Utility: $\text{Utility}(q) = \dfrac{IG(q)}{\text{Cost}(q)}, \quad q^* = \arg\max_{q \in Q_{\text{safe}}} \text{Utility}(q)$

## 2. Provenance & Failure Handling

- Cold-start likelihood tables (`likelihood-expert-v1.0`) are explicitly labeled **`EXPERT_PRIOR`**.
- Missing likelihood tables return `LIKELIHOOD_UNAVAILABLE` and are excluded from EIG-based selection.
- Unexpected observations can **increase** entropy ($\Delta H < 0$); uncertainty is never forced downward.
