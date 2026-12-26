from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class WorkloadConfig:
    run_id: str = "SYNTH-12C07"
    seed: int = 42
    customers: int = 10
    owners: int = 2
    theaters: int = 3
    movies: int = 5
    screens: int = 5
    showtimes: int = 10
    bookings: int = 20
    payments: int = 10
    cancellations: int = 3
    refunds: int = 3
    reviews: int = 10
    settlements: int = 2
    dry_run: bool = False
    timeout_sec: float = 5.0
    gateway_url: str = "http://localhost:8080"
    ro_env_file: str = "backend/.env.test"
    schema_prefix: str = "aura_test_cinebook_"
    ro_view_schema: str = "aura_test_ro_views"

    def load_ro_env(self) -> dict[str, str]:
        p = Path(self.ro_env_file)
        if not p.exists():
            return {}
        out: dict[str, str] = {}
        for ln in p.read_text(encoding="utf-8").splitlines():
            if "=" in ln and not ln.strip().startswith("#"):
                k, v = ln.split("=", 1)
                out[k.strip()] = v.strip()
        return out
