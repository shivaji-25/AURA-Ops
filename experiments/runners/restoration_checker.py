from __future__ import annotations

import json
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RestorationCheckResult:
    all_passed: bool
    status: str  # "RESTORED_VERIFIED" | "FAILED_RESTORATION"
    checks: dict[str, Any] = field(default_factory=dict)


def _http_status(url: str, timeout_sec: float = 5.0) -> tuple[int | None, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout_sec) as resp:
            return int(resp.status), resp.read(2048).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return int(exc.code), ""
    except Exception as exc:
        return None, str(exc)


def verify_environment_restoration(
    *,
    expected_containers: int = 15,
    gateway_base_url: str = "http://localhost:8080",
    backend_base_url: str = "http://127.0.0.1:8000",
    check_docker: bool = True,
) -> RestorationCheckResult:
    """Read-only verification confirming development environment remained intact."""
    checks: dict[str, Any] = {}
    ok = True

    if check_docker:
        try:
            proc = subprocess.run(
                ["docker", "ps", "--format", "{{.Names}}|{{.Status}}"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
            mysql_healthy = any(ln.startswith("cinebook-mysql|") and "healthy" in ln.lower() for ln in lines)
            checks["docker_running_count"] = len(lines)
            checks["docker_expected_count"] = expected_containers
            checks["mysql_healthy"] = mysql_healthy
            if len(lines) < expected_containers or not mysql_healthy:
                ok = False
        except Exception as exc:
            checks["docker_error"] = str(exc)
            ok = False

    cat_code, _ = _http_status(f"{gateway_base_url.rstrip('/')}/api/catalog/theaters")
    checks["catalog_theaters_http"] = cat_code
    if cat_code != 200:
        ok = False

    inv06_code, _ = _http_status(f"{gateway_base_url.rstrip('/')}/api/bookings/internal/active-count")
    checks["inv06_internal_block_http"] = inv06_code
    if inv06_code != 404:
        ok = False

    h_code, h_body = _http_status(f"{backend_base_url.rstrip('/')}/health")
    checks["backend_health_http"] = h_code
    deps_ok = False
    if h_code == 200 and h_body:
        try:
            parsed = json.loads(h_body)
            deps = parsed.get("dependencies", {})
            checks["backend_dependencies"] = deps
            deps_ok = all(deps.get(k) == "ok" for k in ("mysql", "prometheus", "loki", "tempo"))
        except Exception:
            deps_ok = False
    checks["backend_dependencies_ok"] = deps_ok
    if h_code != 200 or not deps_ok:
        ok = False

    return RestorationCheckResult(
        all_passed=ok,
        status="RESTORED_VERIFIED" if ok else "FAILED_RESTORATION",
        checks=checks,
    )
