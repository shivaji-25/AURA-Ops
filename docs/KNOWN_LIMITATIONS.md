# AURA-Ops — Known Limitations (`KNOWN_LIMITATIONS.md`)

> **Date:** `2026-12-26`

1. **Host RAM Constraint:** `15.69 GB` physical RAM (`0.65–0.83 GB` free) prevents running a duplicate 15-container isolated experiment stack or optional exporters (`mysqld-exporter`, `nginx-exporter`).
2. **Pending Approvals:**
   - `12C-01`: `aura_ops_app` MySQL password rotation (≥16 chars) & applying `docker-compose.loopback.override.yml`.
   - `12C-06`: Creating `aura_ops_ro_views` & `aura_ops_ro` (`INV-01..05, 07, 10, 11` remain `INSUFFICIENT_EVIDENCE` live).
   - `BACKUP_AND_RESTORE.md`: Root-level dump/restore drill into disposable `aura_ops_restore_test`.
   - `ADR-001`–`ADR-008`: All remain `Proposed` awaiting formal developer sign-off.
3. **Schema Limitation (`INV-05`):** `cinebook_booking.booking` lacks `cancelled_at`; SQL alone cannot validate the 2-hour cancellation cutoff.
4. **Research Validity:** `RQ1` (`IG_OVER_COST` MRR improvement) is `INCONCLUSIVE` under non-circular mismatched-world testing (`calib=60`, `test=40`, Holm-Bonferroni `α=0.05`). Production probe likelihoods remain `EXPERT_PRIOR`; live Isolation Forest models are `TRAINED` (not held-out `EVALUATED`).
5. **Simulation-Only Remediation:** Zero real automated restarts/rollbacks and zero real MTTR metrics exist.
6. **Optional Local QA Tools Absent:** `eslint`, `@playwright/test`, `ruff`, `mypy`, `pip-audit`, `bandit`, `matplotlib`, and `Pillow` are not installed locally; vector SVGs (`fig01`–`fig15`) and pure-Python security scanning were used instead.
7. **GitHub Hosted CI:** All 4 workflows passed local YAML validation (`YAML_RC=0`) but have not run on GitHub-hosted runners (unpushed local changes).
