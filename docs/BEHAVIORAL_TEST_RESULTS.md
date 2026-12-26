# AURA-Ops Behavioral Test Results (Phase 12C-07)

## 1. Complete Combined Python Regression Suite (Single-Shot)
Command:
`.\backend\.venv\Scripts\python.exe -m pytest tests experiments/tests research/tests -v`

Result: **`100 passed, 0 failed, 0 skipped in 266.97s` (`0:04:26`, exit code `0`)**
Includes:
- `tests/unit/test_phase12c_06_db_evidence_unit.py` (`6` tests)
- `tests/integration/test_phase12c_06_live_integration.py` (`2` tests)
- `tests/integration/test_phase12c_07_workload_integration.py` (`3` tests: isolation/dry-run, `9/11` = `81.82%` isolated live coverage + dev DB untouched, negative `INV-10` settlement overpayment -> `BEHAVIORAL_ANOMALY` -> incident -> RCA -> diagnostics -> audit)

## 2. Frontend & Security Checks
- **Vitest (`frontend`):** `npm test -- --run` -> **`4 passed (4)` in `16.86s`**
- **Vite Production Build (`frontend`):** `npm run build` -> **`2,874 modules transformed`, built in `12.34s`, exit code `0`**
- **Browser Check (`http://localhost:5173`):** Verified auth gate (`GET /api/v1/auth/me` -> HTTP `401`) and Login page rendering (`final_step_2.png`).
- **Security Hygiene (`scripts/security_hygiene_check.py`):** Verified `SECURITY_HYGIENE_OK`.
