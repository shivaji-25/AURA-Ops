# AURA-Ops — Phase 10 React Monitoring Dashboard (`DASHBOARD.md`)

> **Phase:** 10 | **Directory:** `frontend/` | **Stack:** React 18, Vite 5, Recharts, Lucide React, CSS Design Tokens  
> **Proxy:** `vite.config.js` forwards `/api` and `/health` to `http://localhost:8000` (local-first, zero hardcoded secrets).

---

## 1. Implemented Dashboard Views (All 12 Modules)

| Group | View | Backend API Endpoints Used |
| :--- | :--- | :--- |
| **Monitoring** | System Overview | `/api/v1/services`, `/api/v1/incidents`, `/api/v1/anomalies`, `/api/v1/invariants/summary`, `/api/v1/approvals` |
| **Monitoring** | Service Health | `/api/v1/services`, `/api/v1/services/graph` (`catalog ↔ booking` cycle flagged) |
| **Monitoring** | Incident Monitoring | `/api/v1/incidents` (select incident to drive RCA/Evidence/Diagnostics/Verification) |
| **Monitoring** | Anomaly Timeline | `/api/v1/anomalies`, `/api/v1/detection/models` |
| **Intelligent Diagnosis** | Root-Cause Analysis | `/api/v1/rca/incidents/{id}`, `POST /api/v1/rca/analyze/{id}` |
| **Intelligent Diagnosis** | Evidence Explorer | `/api/v1/incidents/{id}/evidence` |
| **Intelligent Diagnosis** | Active Diagnostics | `/api/v1/diagnostics/probes`, `/api/v1/diagnostics/incidents/{id}/history`, `/api/v1/diagnostics/sessions/{session_id}` (Recharts entropy reduction line chart) |
| **Intelligent Diagnosis** | Behavioral Validation | `/api/v1/invariants`, `/api/v1/invariants/summary`, `/api/v1/invariants/evaluations`, `POST /api/v1/invariants/evaluate-all` |
| **Recovery Management** | Recommendations | `/api/v1/remediation/recommendations`, `/api/v1/remediation/actions`, `POST /api/v1/remediation/simulate/{id}` |
| **Recovery Management** | Approval Center | `/api/v1/approvals`, `POST /api/v1/approvals/{id}/approve`, `POST /api/v1/approvals/{id}/reject` |
| **Recovery Management** | Recovery Verification | `/api/v1/remediation/history/{id}` |
| **Recovery Management** | Audit History | `/api/v1/audit`, `/api/v1/audit/verify` |

---

## 2. Run Locally (Windows PowerShell)

```powershell
# Terminal 1 — FastAPI Backend
.\backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — React Dashboard
cd frontend
npm run dev
# Open http://localhost:5173
```

Paste a valid AURA-Ops Bearer JWT in the top bar to load live authenticated data. A persistent `SIMULATION_ONLY` badge reminds operators that Phase 9 recovery actions never touch real containers.
