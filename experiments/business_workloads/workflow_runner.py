from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import asdict

import pymysql

from .config import WorkloadConfig
from .db_seeder import IsolatedSyntheticSeeder
from .evidence_validator import validate_isolated_invariants


def _container_root_password() -> str:
    inspect_out = subprocess.check_output(["docker", "inspect", "cinebook-mysql"], text=True)
    env_list = json.loads(inspect_out)[0]["Config"]["Env"]
    pw = next((item.split("=", 1)[1] for item in env_list if item.startswith("MYSQL_ROOT_PASSWORD=")), None)
    if not pw:
        raise RuntimeError("MYSQL_ROOT_PASSWORD not found")
    return pw


class SyntheticWorkloadRunner:
    """Orchestrates isolated synthetic seeding, validation, and optional cleanup."""

    def __init__(self, cfg: WorkloadConfig) -> None:
        self.cfg = cfg

    def run(self, *, cleanup_after: bool = False) -> dict:
        if self.cfg.dry_run:
            counts = IsolatedSyntheticSeeder(self.cfg).seed()
            return {"mode": "DRY_RUN", "planned_counts": counts}

        conn = pymysql.connect(host="127.0.0.1", port=3307, user="root", password=_container_root_password(), charset="utf8mb4")
        try:
            seeder = IsolatedSyntheticSeeder(self.cfg, admin_conn=conn)
            counts = seeder.seed()
            report = validate_isolated_invariants(self.cfg)
            if cleanup_after:
                seeder.cleanup()
            return {
                "mode": "ISOLATED_LIVE",
                "run_id": self.cfg.run_id,
                "seed": self.cfg.seed,
                "seeded_counts": counts,
                "cleaned_up": cleanup_after,
                "validation": asdict(report),
            }
        finally:
            conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run isolated AURA-Ops synthetic business workload.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--run-id", default="SYNTH-12C07")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--cleanup", action="store_true")
    args = parser.parse_args()

    cfg = WorkloadConfig(seed=args.seed, run_id=args.run_id, dry_run=args.dry_run)
    out = SyntheticWorkloadRunner(cfg).run(cleanup_after=args.cleanup)
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
