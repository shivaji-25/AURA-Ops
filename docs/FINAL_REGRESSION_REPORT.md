# AURA-Ops — Final Regression Report (`FINAL_REGRESSION_REPORT.md`)

> **Date:** `2026-12-26` | **Rule:** Zero conflated reruns; all unperformed optional checks reported explicitly.

| Suite | Command / Task | Passed | Failed | Skipped | Duration | Exit Code |
| :--- | :--- | :-: | :-: | :-: | :---: | :-: |
| **Complete Python Suite** (`tests/`, `experiments/tests/`, `research/tests/`) | `task-2532` (`pytest ... -v`) | **`89`** | **`0`** | **`0`** | `203.86s` | **`0`** |
| **Frontend Vitest** | `task-2491` (`npm test -- --run`) | **`4`** | **`0`** | **`0`** | `19.94s` | **`0`** |
| **Frontend Vite Build** | `task-2491` (`npm run build`) | **`2,874` modules** | `0` | — | `18.56s` | **`0`** |
| **Security Hygiene Scan** | `scripts/security_hygiene_check.py` | **`292` files clean** | `0` | — | `<1s` | **`0`** |
| **Backend Bytecode Compile** | `python -m compileall -q backend/app` | **OK** | `0` | — | `<1s` | **`0`** |
| **CI Workflow YAML Parse** | `.github/workflows/*.yml` (`4` files) | **`4`** | `0` | — | `<1s` | **`0`** |
| **Playwright E2E** | *Unperformed* | — | — | — | — | `NOT_INSTALLED` |
| **ESLint CLI** | *Unperformed* (`eslint.config.js` ready) | — | — | — | — | `NOT_INSTALLED` |
| **GitHub-Hosted CI Runs** | *Unperformed* (local changes unpushed) | — | — | — | — | `NOT_PUSHED` |
