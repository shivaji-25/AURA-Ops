# AURA-Ops Database Backup, Restore & Proposed Migrations

## 1. Alembic Revision State
- **Current DB Revision:** `0007_phase12b_auth_users` (single head, zero schema drift).

## 2. Non-Destructive Backup & Restore Commands (Windows PowerShell)
```powershell
# Logical backup of aura_ops without altering running containers or volumes
docker exec cinebook-mysql mysqldump --single-transaction --routines --triggers -u root -p aura_ops > aura_ops_backup.sql

# Restore into an isolated verification database before touching production/dev
docker exec -i cinebook-mysql mysql -u root -p aura_ops_restore_test < aura_ops_backup.sql
```

## 3. Proposed Additive Migration (Awaiting Explicit Approval)
- **Target Table:** `incidents`
- **Proposed Index:** `CREATE INDEX idx_incidents_status_started ON incidents (status, started_at);`
- **Justification:** `EXPLAIN SELECT * FROM incidents WHERE status='OPEN' ORDER BY started_at DESC LIMIT 50` currently performs `type=ALL` + `Using filesort`. Additive index only; zero data loss; rollback via `DROP INDEX idx_incidents_status_started ON incidents;`.
