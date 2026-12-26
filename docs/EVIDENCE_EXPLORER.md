# Module 06 — Evidence Explorer (`EVIDENCE_EXPLORER.md`)

> **Scope:** Module 06 — Evidence Explorer (`SIMULATION_ONLY` preserved; stopped before Module 07 — Active Diagnostics)

## Architecture
- **Frontend:** [EvidenceExplorerPage.jsx](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/frontend/src/pages/EvidenceExplorerPage.jsx) + [useEvidenceData.js](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/frontend/src/hooks/useEvidenceData.js)
- **Backend:** [evidence_repo.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/repositories/evidence_repo.py), [evidence_service.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/services/evidence_service.py), [evidence.py (routes)](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/api/routes/evidence.py), [evidence.py (schema)](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/schemas/evidence.py)
- **Polling:** `10s` list/summary, `20s` unified timeline & recovery verification (pauses when hidden, refreshes on focus, halts on `401`). Never writes evidence, triggers RCA, or runs probes automatically.
- **Storage Separation:** Compact redacted references live in MySQL `aura_ops.evidence_references` (`uk_evidence_incident_hash`, concurrency-safe dedup via `IntegrityError` handling); full metrics/logs/traces remain in Prometheus, Loki, and Tempo.
- **Grafana Deep Links:** Properly JSON-encoded (`quote(json.dumps(...))`) Explore URLs for `aura-loki` and `aura-tempo` alongside `cinebook-app-obs`.
- **Simulated Recovery:** `GET /api/v1/evidence/recovery-verification` and the `Recovery Verification` tab explicitly label every row `SIMULATION_ONLY` — simulated verification never proves a real CineBook container recovered.
