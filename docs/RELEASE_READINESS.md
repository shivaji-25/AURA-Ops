# AURA-Ops — Release Readiness Summary (`RELEASE_READINESS.md`)

> **Date:** `2026-12-26` | **Scope:** Phases `0–12F` complete for authorized scope — ready for **Phase 13** (research paper, college report, slides, demo script). **NOT** claiming production cloud readiness or peer-reviewed novelty.

## Dimension-by-Dimension Readiness (61-Item RTM Basis)

| Dimension | Status / Evidence | Notes |
| :--- | :--- | :--- |
| **Engineering Completion** | **Strong (`45/61` = `73.77%` `VERIFIED_COMPLETE`)** | FastAPI, `18` MySQL tables, anomaly detection, RCA (`v1.0`/`v1.1`), `9` probes, `11` invariants, `SIMULATION_ONLY` remediation |
| **Dashboard Completion** | **Working (`12` views, `4/4` Vitest, `vite build` `RC=0`)** | ESLint config ready; Playwright E2E pending install |
| **Experimental Verification** | **Tier A Complete (`P12D-D6A7A639`, zero leakage)** | Tier B isolated live fault runs pending `FreeRAM_GB >= 2.0` |
| **Research Validation** | **Honest & Reproducible (`B1–B5`, `A1–A7`, `15` SVGs)** | `RQ1=INCONCLUSIVE`, `RQ2–RQ5=PARTIALLY_SUPPORTED`; zero Holm-Bonferroni sig pairs on non-circular world |
| **Security Readiness** | **Core Complete (`0` secret leaks in `292` files)** | Pending approval: `12C-01` password rotation + loopback override; `12C-06` RO DB views |
| **Deployment Readiness** | **Local Dev Ready (No Auto-Prod Deploy)** | `4` CI workflows locally validated (`YAML_RC=0`); hosted runs pending push approval |

## Beginner-Friendly Windows Startup Reference
1. Ensure Docker Desktop is running (`15/15` containers `Up`).
2. Start backend: `.\backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`
3. Start frontend: `Set-Location frontend; npm run dev` → open `http://localhost:5173`.
4. Run full tests: `.\backend\.venv\Scripts\python.exe -m pytest tests experiments/tests research/tests -v`.
