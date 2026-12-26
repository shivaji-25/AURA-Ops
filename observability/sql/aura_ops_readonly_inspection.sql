-- AURA-Ops Safe Read-Only MySQL Workbench Inspection Queries
-- Never selects password hashes, JWTs, cookies, or customer PII.
USE aura_ops;

-- 1. Table Inventory & Size (MB)
SELECT
    table_name,
    engine,
    table_collation,
    table_rows AS estimated_rows,
    ROUND((data_length + index_length) / 1024 / 1024, 3) AS size_mb
FROM information_schema.tables
WHERE table_schema = 'aura_ops'
ORDER BY size_mb DESC, table_name ASC;

-- 2. Service Health Distribution
SELECT health_status, COUNT(*) AS total
FROM services
GROUP BY health_status;

-- 3. Incident Counts by Source & Status
SELECT source, status, severity, COUNT(*) AS total
FROM incidents
GROUP BY source, status, severity
ORDER BY status, total DESC;

-- 4. Anomaly Statistics by Detector & Severity
SELECT detector_name, severity, COUNT(*) AS total
FROM anomalies
GROUP BY detector_name, severity
ORDER BY total DESC;

-- 5. RCA Analysis & Candidate Summary
SELECT ranking_version, analysis_status, COUNT(*) AS analyses
FROM rca_analyses
GROUP BY ranking_version, analysis_status;

-- 6. Diagnostic Session Summary
SELECT stopping_reason, COUNT(*) AS sessions,
       ROUND(AVG(entropy_reduction_bits), 4) AS avg_entropy_reduction
FROM diagnostic_sessions
GROUP BY stopping_reason;

-- 7. Behavioral Invariant Coverage
SELECT status, source_type, COUNT(*) AS evaluations
FROM invariant_evaluations
GROUP BY status, source_type;

-- 8. Pending & Decided Recovery Approvals
SELECT status, COUNT(*) AS total
FROM recovery_approvals
GROUP BY status;

-- 9. Simulated Recovery Execution Summary
SELECT execution_mode, status, rollback_outcome, COUNT(*) AS total
FROM recovery_executions
GROUP BY execution_mode, status, rollback_outcome;

-- 10. Audit Event Counts & Outcome Lengths
SELECT event_type, outcome, COUNT(*) AS total
FROM audit_events
GROUP BY event_type, outcome
ORDER BY total DESC;

-- 11. User Role Counts (no password hashes)
SELECT role, is_active, COUNT(*) AS total
FROM aura_ops_users
GROUP BY role, is_active;
