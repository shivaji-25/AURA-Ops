# AURA-Ops — Database Backup & Restoration Procedure (`BACKUP_AND_RESTORE.md`)

> **Scope:** Isolated `aura_ops` schema (`18` tables, Alembic head `0007_phase12b_auth_users`). **NEVER** dump/restore over `cinebook_*` business databases or run `docker compose down -v`.  
> **Live Verified Snapshot (`2026-12-26`):** `alembic=0007_phase12b_auth_users`, `table_count=18`, `audit_events=370`, `services=9`, `incidents=46`, `anomalies=33`, `rca_analyses=65`, `root_cause_candidates=2121`, `diagnostic_sessions=13`, `probe_executions=26`, `behavioral_invariants=11`, `invariant_evaluations=143`, `evidence_references=101`, `remediation_actions=10`, `recovery_approvals=10`, `recovery_executions=9`, `recovery_verifications=9`, `aura_ops_users=1`, `revoked_tokens=0`.

## 1. Secure Backup Procedure (Local PowerShell — Zero Secrets Printed)

```powershell
# Store outside Git (already ignored by .gitignore: *.dump / *.sql.gz)
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$outDir = "backups"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

# Prompts interactively for password (never put password in command line!)
docker exec -it cinebook-mysql mysqldump `
  -h 127.0.0.1 -P 3306 -u aura_ops_app -p `
  --single-transaction --routines --triggers --no-tablespaces `
  aura_ops > "$outDir\aura_ops_$stamp.dump"

# Compute SHA-256 checksum for integrity verification
Get-FileHash "$outDir\aura_ops_$stamp.dump" -Algorithm SHA256
```

## 2. Isolated Restoration Drill (Disposable Test Database Only)

> **Never overwrite `aura_ops` or any `cinebook_*` schema.** Restore into a disposable `aura_ops_restore_test` schema only when authorized with root credentials:

```sql
CREATE DATABASE aura_ops_restore_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```
```powershell
Get-Content "backups\aura_ops_<STAMP>.dump" | docker exec -i cinebook-mysql mysql -u root -p aura_ops_restore_test
```

## 3. Post-Restore Verification Checklist
1. Confirm `SHOW TABLES` count matches **`18`**.
2. Confirm `SELECT version_num FROM alembic_version;` returns **`0007_phase12b_auth_users`**.
3. Compare row counts against snapshot above (`services=9`, `audit_events=370`, etc.).
4. Verify SHA-256 audit chain integrity via `AuditService(db).verify_chain()` (`intact=True`).
5. Drop disposable test schema when finished: `DROP DATABASE aura_ops_restore_test;`.

## 4. Retention & Protection
- Keep last 7 daily + 4 weekly backups outside OneDrive/Git sync or encrypted at rest.
- Status: **Procedure documented & live schema verified (`2026-12-26`)**; full root-level dump+restore execution into `aura_ops_restore_test` remains pending developer authorization.
