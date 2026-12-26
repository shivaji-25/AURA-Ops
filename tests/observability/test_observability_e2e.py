"""End-to-end verification tests for AURA-Ops Phase 2 & Phase 3 integration.

Requires live MyCineBook and observability containers (`metrics`, `logging`, `tracing`
profiles). Does NOT perform destructive fault injection or mutate MyCineBook DB rows
(only executes safe reads, admin login, and unauthenticated 403 RBAC checks).
"""

from __future__ import annotations

import base64
import json
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
SPRING_SERVICES = [
    "api-gateway",
    "auth-service",
    "catalog-service",
    "booking-service",
    "payment-service",
    "notification-service",
    "admin-service",
]


def _load_env_file(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        data[k.strip()] = v.strip()
    return data


def _http_request(
    url: str,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 20,
) -> tuple[int, Any]:
    req_headers = {"Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    payload = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=payload, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, raw


@pytest.fixture(scope="module")
def cinebook_env() -> dict[str, str]:
    return _load_env_file(ROOT_DIR / "MyCineBook" / ".env")


@pytest.fixture(scope="module")
def obs_env() -> dict[str, str]:
    return _load_env_file(ROOT_DIR / "observability" / ".env")


@pytest.fixture(scope="module")
def grafana_headers(obs_env: dict[str, str]) -> dict[str, str]:
    token = base64.b64encode(
        f"{obs_env['GF_SECURITY_ADMIN_USER']}:{obs_env['GF_SECURITY_ADMIN_PASSWORD']}".encode("utf-8")
    ).decode("ascii")
    return {"Authorization": f"Basic {token}"}


@pytest.fixture(scope="module")
def admin_token(cinebook_env: dict[str, str]) -> str:
    status, body = _http_request(
        "http://localhost:8080/api/auth/admin/login",
        method="POST",
        body={
            "email": cinebook_env["APP_SEED_ADMIN_EMAIL"],
            "password": cinebook_env["APP_SEED_ADMIN_PASSWORD"],
        },
    )
    assert status == 200
    assert body["data"]["role"] == "ADMIN"
    return body["data"]["accessToken"]


def test_cinebook_frontend_and_catalog_workflows() -> None:
    st_fe, html = _http_request("http://localhost:80/")
    assert st_fe == 200
    assert "CineBook" in str(html)

    st_th, th = _http_request("http://localhost:8080/api/catalog/theaters")
    assert st_th == 200
    assert isinstance(th, dict)

    st_mv, mv = _http_request("http://localhost:8080/api/catalog/movies/featured")
    assert st_mv == 200
    assert isinstance(mv, dict)


def test_cinebook_rbac_and_admin_dashboard(admin_token: str) -> None:
    # Unauthenticated admin call must be rejected (403) and also populates 4xx metric for Panel 7.
    st_unauth, _ = _http_request("http://localhost:8080/api/admin/dashboard")
    assert st_unauth == 403

    st_dash, dash = _http_request(
        "http://localhost:8080/api/admin/dashboard",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert st_dash == 200
    assert "customerCount" in dash.get("data", {})


def test_internal_endpoints_not_exposed_to_host() -> None:
    for port in (8085, 9091, 4317, 4318):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(1.0)
            assert sock.connect_ex(("127.0.0.1", port)) != 0, f"Port {port} should not bind on host"

    st_gw_prom, _ = _http_request("http://localhost:8080/actuator/prometheus")
    assert st_gw_prom in (401, 403, 404)


def test_internal_actuator_health_and_prometheus_endpoints() -> None:
    for svc in SPRING_SERVICES:
        res_h = subprocess.run(
            ["docker", "exec", "cinebook-api-gateway", "wget", "-qO-", f"http://{svc}:9091/actuator/health"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert res_h.returncode == 0, f"{svc} health failed: {res_h.stderr or res_h.stdout}"
        assert json.loads(res_h.stdout).get("status") == "UP"

        res_p = subprocess.run(
            ["docker", "exec", "cinebook-api-gateway", "wget", "-qO-", f"http://{svc}:9091/actuator/prometheus"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert res_p.returncode == 0
        assert "jvm_memory_used_bytes" in res_p.stdout

    # Sensitive non-whitelisted actuator endpoint (/actuator/env) must be blocked (404).
    res_env = subprocess.run(
        [
            "docker",
            "exec",
            "cinebook-api-gateway",
            "wget",
            "-qS",
            "-O",
            "/dev/null",
            "http://api-gateway:9091/actuator/env",
        ],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert "404 Not Found" in (res_env.stderr + res_env.stdout)


def test_prometheus_targets_up_and_metric_counter_increments() -> None:
    st_t, targets = _http_request("http://127.0.0.1:9090/api/v1/targets")
    assert st_t == 200
    active = targets["data"]["activeTargets"]
    assert len(active) == 8
    assert all(t["health"] == "up" for t in active)

    q = urllib.parse.quote('sum(http_server_requests_seconds_count{service="catalog-service"})')
    _, before_res = _http_request(f"http://127.0.0.1:9090/api/v1/query?query={q}")
    before_val = float(before_res["data"]["result"][0]["value"][1])

    for _ in range(3):
        st, _ = _http_request("http://localhost:8080/api/catalog/theaters")
        assert st == 200

    deadline = time.time() + 45
    after_val = before_val
    while time.time() < deadline:
        _, after_res = _http_request(f"http://127.0.0.1:9090/api/v1/query?query={q}")
        after_val = float(after_res["data"]["result"][0]["value"][1])
        if after_val > before_val:
            break
        time.sleep(2)
    assert after_val > before_val


def test_grafana_datasources_and_dashboard_panels(grafana_headers: dict[str, str]) -> None:
    st_h, health = _http_request("http://127.0.0.1:3000/api/health")
    assert st_h == 200
    assert health.get("database") == "ok"

    st_ds, datasources = _http_request("http://127.0.0.1:3000/api/datasources", headers=grafana_headers)
    assert st_ds == 200
    uids = {ds["uid"] for ds in datasources}
    assert {"aura-prometheus", "aura-loki", "aura-tempo"}.issubset(uids)

    dash = json.loads((ROOT_DIR / "observability" / "grafana" / "dashboards" / "cinebook-observability.json").read_text(encoding="utf-8"))
    now_ms = int(time.time() * 1000)
    from_ms = now_ms - 1800 * 1000

    # Wait briefly if needed so the unauthenticated 403 generated above is scraped for Panel 7.
    time.sleep(2)

    for panel in dash["panels"]:
        queries = []
        for target in panel["targets"]:
            expr = target["expr"].replace('service=~"$service"', 'service=~".*"')
            queries.append(
                {
                    "refId": target["refId"],
                    "datasource": {"type": "prometheus", "uid": "aura-prometheus"},
                    "expr": expr,
                    "range": True,
                    "instant": False,
                }
            )
        st_q, q_res = _http_request(
            "http://127.0.0.1:3000/api/ds/query",
            method="POST",
            headers=grafana_headers,
            body={"queries": queries, "from": str(from_ms), "to": str(now_ms)},
        )
        assert st_q == 200
        for target in panel["targets"]:
            ref_result = q_res["results"][target["refId"]]
            assert ref_result.get("error") is None, f"Panel {panel['title']} error: {ref_result.get('error')}"
            assert len(ref_result.get("frames", [])) >= 1, f"Panel {panel['title']} ref {target['refId']} returned no frames"


def test_loki_log_ingestion_and_sensitive_data_redaction(
    cinebook_env: dict[str, str],
    grafana_headers: dict[str, str],
    admin_token: str,
) -> None:
    st_ready, ready_body = _http_request("http://127.0.0.1:3100/ready")
    assert st_ready == 200
    assert "ready" in str(ready_body)

    now_ns = int(time.time() * 1e9)
    start_ns = now_ns - 6 * 3600 * int(1e9)  # Cover container startup logs when stack runs >1h
    st_lbl, lbl_res = _http_request(
        f"http://127.0.0.1:3100/loki/api/v1/label/service/values?start={start_ns}&end={now_ns}"
    )
    assert st_lbl == 200
    services = set(lbl_res.get("data", []))
    assert set(SPRING_SERVICES).issubset(services)

    secret_pw = cinebook_env["APP_SEED_ADMIN_PASSWORD"]
    for leaked_term in (secret_pw, "eyJ"):
        q = urllib.parse.quote(f'{{container=~"cinebook-.*"}} |= `{leaked_term}`')
        st_leak, leak_res = _http_request(
            f"http://127.0.0.1:3100/loki/api/v1/query_range?query={q}&start={start_ns}&end={now_ns}&limit=5"
        )
        assert st_leak == 200
        assert len(leak_res.get("data", {}).get("result", [])) == 0

    st_gl, gl_res = _http_request(
        "http://127.0.0.1:3000/api/ds/query",
        method="POST",
        headers=grafana_headers,
        body={
            "queries": [
                {
                    "refId": "A",
                    "datasource": {"type": "loki", "uid": "aura-loki"},
                    "expr": '{service="admin-service"}',
                    "queryType": "range",
                }
            ],
            "from": str(int((time.time() - 6 * 3600) * 1000)),
            "to": str(int(time.time() * 1000)),
        },
    )
    assert st_gl == 200
    assert gl_res["results"]["A"].get("error") is None
    assert len(gl_res["results"]["A"].get("frames", [])) >= 1


def test_tempo_distributed_trace_and_log_correlation(
    admin_token: str,
    grafana_headers: dict[str, str],
) -> None:
    import re
    import secrets

    # Inject a unique W3C traceparent header so this test correlates deterministically
    # with its exact /api/admin/dashboard request (no historical trace matching, no
    # Actuator noise, no clock-skew or /api/search indexing lag).
    req_trace_id = secrets.token_hex(16)
    req_span_id = secrets.token_hex(8)
    traceparent = f"00-{req_trace_id}-{req_span_id}-01"

    st_dash, _ = _http_request(
        "http://localhost:8080/api/admin/dashboard",
        headers={
            "Authorization": f"Bearer {admin_token}",
            "traceparent": traceparent,
        },
    )
    assert st_dash == 200

    # Poll Tempo directly by exact trace_id (O(1) lookup; waits for OTel batch flush).
    multi_trace_id: str | None = None
    multi_services: set[str] = set()
    deadline = time.time() + 45
    while time.time() < deadline:
        st_t, full = _http_request(f"http://127.0.0.1:3200/api/traces/{req_trace_id}")
        if st_t == 200 and isinstance(full, dict):
            svcs: set[str] = set()
            for batch in full.get("batches", []):
                for attr in batch.get("resource", {}).get("attributes", []):
                    if attr.get("key") == "service.name":
                        svcs.add(attr["value"]["stringValue"])
            if len(svcs) >= 3 and {"api-gateway", "admin-service"}.issubset(svcs):
                multi_trace_id = req_trace_id
                multi_services = svcs
                break
        time.sleep(2)

    assert multi_trace_id is not None, (
        f"Expected >=3 service distributed trace for trace_id={req_trace_id} "
        f"(last seen services={sorted(multi_services)})"
    )
    assert {"api-gateway", "admin-service"}.issubset(multi_services)

    # Verify Grafana -> Tempo datasource can query that distributed trace by traceId.
    st_gt, gt_res = _http_request(
        "http://127.0.0.1:3000/api/ds/query",
        method="POST",
        headers=grafana_headers,
        body={
            "queries": [
                {
                    "refId": "A",
                    "datasource": {"type": "tempo", "uid": "aura-tempo"},
                    "queryType": "traceId",
                    "query": multi_trace_id,
                }
            ],
            "from": str(int((time.time() - 3600) * 1000)),
            "to": str(int(time.time() * 1000)),
        },
    )
    assert st_gt == 200
    assert gt_res["results"]["A"].get("error") is None
    assert len(gt_res["results"]["A"].get("frames", [])) >= 1

    # Verify Loki stores trace_id MDC correlation on application logs.
    # Note: MyCineBook Spring Boot emits DispatcherServlet INFO logs on first request
    # after boot (not on every subsequent HTTP 200). Use a bounded 24h window and verify
    # valid 32-hex trace_id and 16-hex span_id formatting on the emitted log line.
    now_ns = int(time.time() * 1e9)
    start_ns = now_ns - 24 * 3600 * int(1e9)
    loki_q = urllib.parse.quote('{service="admin-service"} |= "trace_id="')
    st_lk, lk_res = _http_request(
        f"http://127.0.0.1:3100/loki/api/v1/query_range?query={loki_q}&start={start_ns}&end={now_ns}&limit=5"
    )
    assert st_lk == 200
    streams = lk_res.get("data", {}).get("result", [])
    assert len(streams) >= 1, "Expected admin-service MDC trace_id logs in Loki within bounded 24h window"
    import re
    sample_line = streams[0]["values"][0][1]
    assert re.search(r"trace_id=[0-9a-f]{32}\b", sample_line), f"Missing 32-hex trace_id in log: {sample_line}"
    assert re.search(r"span_id=[0-9a-f]{16}\b", sample_line), f"Missing 16-hex span_id in log: {sample_line}"
