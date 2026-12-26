# AURA-Ops — Research Limitations & Threats to Validity (`RESEARCH_LIMITATIONS.md`)

> **Date:** `2026-12-26`

1. **No Live Multi-Node Fault Corpus (External Validity):** Host free RAM (`0.65 GB`) precluded running the minimal isolated Compose stack (`docker-compose.isolated-exp.yml`). `F02–F12` remain `TELEMETRY_REPLAY` / `FIXTURE_BASED` / `SIMULATED`.
2. **Small RCA Baseline Sample (`N=11`):** `F02–F12` covers 11 distinct scenarios (1 instance each) — adequate for engineering/mechanism validation, **insufficient** for publication-grade statistical power.
3. **Uncalibrated Cold-Start Priors (Internal Validity):** Production probe likelihoods remain `EXPERT_PRIOR`; the empirical calibration comparison in Phase 12E used a synthetic mismatched `calib=60` split, not real production incidents.
4. **Live Behavioral Evidence Gap:** `10/11` invariants stay `INSUFFICIENT_EVIDENCE` live pending approval of `12C-06` RO DB views, and `cinebook_booking.booking` lacks `cancelled_at` (`INV-05`).
5. **Simulated Remediation Only (Construct Validity):** All remediation outcomes are `SIMULATION_ONLY`; zero real restarts, zero real rollbacks, and zero real MTTR values exist.
6. **Figure Formats:** Academic vector SVGs (`fig01`–`fig15`) + CSV source tables were generated directly without installing `matplotlib`/`Pillow`; PNG 300 DPI / PDF export requires installing those optional packages or headless browser rendering.
7. **Known `MyCineBook` Baseline Defects & Exporter Gaps:** `mysql-db` and `frontend` lack Prometheus exporters (`F07` missed detection); baseline bugs (`INV-04`, `INV-10`, `INV-11`) must remain tagged `BASELINE_KNOWN`.
8. **Global Novelty Not Claimed:** Existing evidence demonstrates an auditable, uncertainty-aware engineering prototype — **not** peer-reviewed SOTA superiority.
