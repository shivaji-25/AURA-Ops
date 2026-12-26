# AURA-Ops — CI/CD Workflows (`CI_CD.md`)

> **Date:** `2026-12-26` | **Local Validation:** All 4 workflows passed YAML parsing (`YAML_RC=0`), and equivalent local checks passed (`89/89` pytest, `4/4` Vitest, `vite build`, `compileall`, `security_hygiene_check.py`).  
> **Important Distinction:** Workflows have been **locally authored and validated** — they have **not** yet executed on GitHub-hosted runners (requires pushing changes to GitHub after approval).

| Workflow File | Trigger Paths | Jobs | Permissions | Deployment? |
| :--- | :--- | :--- | :---: | :---: |
| [backend-ci.yml](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/.github/workflows/backend-ci.yml) | `backend/**`, `tests/unit/**` | Python `3.13`, `compileall`, `pytest tests/unit/` | `contents: read` | **None** |
| [frontend-ci.yml](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/.github/workflows/frontend-ci.yml) | `frontend/**` | Node `20`, `npm ci`, Vitest, `npm run build` | `contents: read` | **None** |
| [research-ci.yml](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/.github/workflows/research-ci.yml) | `research/**`, `experiments/**` | `pytest experiments/tests/ research/tests/`, legacy dataset exclusion check | `contents: read` | **None** |
| [security-ci.yml](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/.github/workflows/security-ci.yml) | `push`/`pull_request` on `main` | `python scripts/security_hygiene_check.py` | `contents: read` | **None** |

## Local vs Hosted Tests
- Hosted CI intentionally runs only stack-independent unit, research, build, and hygiene checks (`AUTH_REQUIRED=true`, ephemeral test JWT secret, `sqlite://`).
- Live integration & observability E2E suites (`tests/integration/`, `tests/observability/`) require the local Docker `MyCineBook` + observability stack and run locally via:
  ```powershell
  .\backend\.venv\Scripts\python.exe -m pytest tests experiments/tests research/tests -v
  ```
- **Zero automatic production deployment** is enabled.
