# AURA-Ops — Final Completion Roadmap (`FINAL_COMPLETION_ROADMAP.md`)

> **Recommended order strictly before Phase 13 (Paper, Report, PPT & Final Demo).**

| Step | Scope | Key Actions | Priority |
| :-: | :--- | :--- | :-: |
| **12B** | **Login, Bug Fixes & Dashboard Polish** | Fix `api.js` (`/health` & `/audit/verify-chain` + `.intact`); add interactive login/users/logout + role-based UI + React Flow dependency graph + `diagnosticUtilities` view + global filters + Vitest/Playwright tests | **HIGH** |
| **12C** | **Observability & Behavioral Wiring** | Wire `rca_integration.py` & `diagnostics_integration.py` into `RcaService`/`DiagnosticsService`; add `InvariantScheduler`; seek approval for [READ_ONLY_EVIDENCE_ACCESS_PLAN.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/READ_ONLY_EVIDENCE_ACCESS_PLAN.md); optionally add `mysqld_exporter` & Nginx exporter | **CRITICAL** |
| **12D** | **Non-Leaking Live Isolated Experiments** | Refactor `experiment_runner.py` to invoke real `RcaEngine` (remove hardcoded `rank=1`); reclassify `F01` as `LIVE_DEV_MEASUREMENT`; execute lightweight isolated live fault runs when sufficient RAM/cloud testbed is available | **CRITICAL** |
| **12E** | **Full Baselines, Ablations & Calibration** | Implement `research/baselines/` (`B1–B5`) & `research/ablations/` (`A2–A7`); remove circular outcome sampling; evaluate Isolation Forest on held-out labeled telemetry; report Holm-Bonferroni adjusted p-values & empirical likelihood calibration; expand `N` so CIs narrow | **CRITICAL** |
| **12F** | **Hardening, Git, CI/CD & Final Regression** | Restrict `0.0.0.0` Docker bindings to `127.0.0.1`; `git init` + GitHub Actions CI; API rate limiting; backup/restore drill; formally review/accept `ADR-001`..`008` (fix `ADR-008` `8 GB → 16 GB`); run full green single-shot test suite + `pip-audit`/`npm audit` | **HIGH** |
| **13** | **Research Paper, Thesis Report, PPT & Demo** | Compile verified results, figures, limitations, and live demo script — **only after 12B–12F** | Final |
