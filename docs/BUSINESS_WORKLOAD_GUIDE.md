# AURA-Ops Business Workload Guide (Windows PowerShell)

## Dry-Run Plan
```powershell
.\backend\.venv\Scripts\python.exe -m experiments.business_workloads.workflow_runner --seed 42 --run-id SYNTH-12C07 --dry-run
```

## Isolated Live Seed + Invariant Validation
```powershell
.\backend\.venv\Scripts\python.exe -m experiments.business_workloads.workflow_runner --seed 42 --run-id SYNTH-12C07
```

## Isolated Seed + Validate + Cleanup
```powershell
.\backend\.venv\Scripts\python.exe -m experiments.business_workloads.workflow_runner --seed 42 --run-id SYNTH-12C07 --cleanup
```

## Safety Guardrails
- `assert_isolated_test_schema()` rejects any schema not prefixed with `aura_test_cinebook_`.
- `assert_synthetic_email()` requires `@aura-test.invalid`.
- Zero external payment API calls, emails, or SMS.
