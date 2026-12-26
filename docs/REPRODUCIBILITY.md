# AURA-Ops — Reproducibility Guide (`REPRODUCIBILITY.md`)

> **Date:** `2026-12-26` | **Python:** `3.14.3` (`backend/.venv`) | **OS:** Windows 11 (`15.69 GB` RAM, `12` CPUs)

## Reproduce Every Phase 12D & 12E Artifact

```powershell
# 1. Run full single-shot Python regression suite (89 tests)
.\backend\.venv\Scripts\python.exe -m pytest tests experiments/tests research/tests -v

# 2. Reproduce Phase 12D datasets (F01 live dev + F02-F12 zero-leakage replay)
.\backend\.venv\Scripts\python.exe -m experiments.runners.experiment_runner

# 3. Reproduce Phase 12E full evaluation (B1-B5, A1-A7, non-circular active obs, ML, stats, 8 CSVs, 15 SVGs)
.\backend\.venv\Scripts\python.exe -m research.evaluation.phase12e_runner

# 4. Frontend tests & production build
Set-Location frontend; npm test -- --run; npm run build
```

## Immutable Checksums & Fixed Seeds
- Historical Phase 11 (excluded from RCA accuracy): `experiments/results/RUN-A6592069.json` (`sha256: be9a7cc7b75040a8d53687bf926de33e4b2d36cb0bb1eb95b66825c19e47a118`).
- Phase 12D run: `P12D-D6A7A639` (`seed=42`, `config_version="exp-phase12d-v1.0"`).
- Historical Phase 12 circular benchmark: `research/results/phase12_evaluation.json` (`seed=2026`, `N=30`).
- Phase 12E non-circular evaluation: `research/results/phase12e_full_evaluation.json` (`seed=2027`, `calib=60`, `test=40`).
- ML detection evaluation: `seed=2026`, `train=120` normal-only, `test=60` held-out.
