from __future__ import annotations

import threading
import time
from typing import Any
from urllib.parse import urlparse

import httpx


class AdapterUnavailableError(RuntimeError):
    """Raised when an external observability backend cannot be reached."""


class AdapterQueryError(RuntimeError):
    """Raised when an observability backend rejects or returns invalid data."""


class HttpTelemetryClient:
    """Bounded HTTPX GET helper with keep-alive connection pooling, timeout, and retries."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout_sec: float = 5.0,
        max_retries: int = 1,
        circuit_cooldown_sec: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        self.circuit_cooldown_sec = max(0.0, float(circuit_cooldown_sec))
        self._transport = transport
        self._pool: httpx.Client | None = None
        self._lock = threading.Lock()
        self._circuit_open_until: float = 0.0

    def _is_circuit_open(self) -> bool:
        return self.circuit_cooldown_sec > 0.0 and time.monotonic() < self._circuit_open_until

    def _trip_circuit(self) -> None:
        if self.circuit_cooldown_sec > 0.0:
            self._circuit_open_until = time.monotonic() + self.circuit_cooldown_sec

    def _reset_circuit(self) -> None:
        self._circuit_open_until = 0.0

    def _get_client(self) -> httpx.Client:
        if self._pool is None or self._pool.is_closed:
            with self._lock:
                if self._pool is None or self._pool.is_closed:
                    is_local = urlparse(self.base_url).hostname in {"127.0.0.1", "localhost", "::1"}
                    self._pool = httpx.Client(
                        timeout=self.timeout_sec,
                        transport=self._transport,
                        limits=httpx.Limits(max_connections=8, max_keepalive_connections=8),
                        trust_env=not is_local,
                    )
        return self._pool

    def close(self) -> None:
        if self._pool is not None and not self._pool.is_closed:
            self._pool.close()

    def get_json(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if self._is_circuit_open():
            raise AdapterUnavailableError(f"Telemetry backend circuit open (unreachable): {self.base_url}")
        url = f"{self.base_url}/{path.lstrip('/')}"
        last_exc: Exception | None = None
        client = self._get_client()
        for attempt in range(self.max_retries + 1):
            try:
                response = client.get(url, params=params)
                self._reset_circuit()
                if response.status_code >= 500:
                    raise AdapterUnavailableError(f"Upstream {self.base_url} returned HTTP {response.status_code}")
                if response.status_code >= 400:
                    raise AdapterQueryError(f"Query rejected with HTTP {response.status_code}")
                try:
                    data = response.json()
                except ValueError as exc:
                    raise AdapterQueryError("Invalid JSON response from telemetry backend") from exc
                if not isinstance(data, dict):
                    raise AdapterQueryError("Unexpected non-object JSON payload from telemetry backend")
                return data
            except httpx.ConnectError as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(0.15 * (attempt + 1))
                    continue
                self._trip_circuit()
                raise AdapterUnavailableError(f"Telemetry backend unreachable: {type(exc).__name__}") from exc
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(0.15 * (attempt + 1))
                    continue
                raise AdapterUnavailableError(f"Telemetry backend unreachable: {type(exc).__name__}") from exc
            except AdapterUnavailableError as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(0.15 * (attempt + 1))
                    continue
                raise
        raise AdapterUnavailableError(f"Telemetry backend unreachable: {type(last_exc).__name__}")

    def check_get_ok(self, path: str, params: dict[str, Any] | None = None) -> bool:
        if self._is_circuit_open():
            return False
        url = f"{self.base_url}/{path.lstrip('/')}"
        try:
            response = self._get_client().get(url, params=params, timeout=min(self.timeout_sec, 3.0))
            self._reset_circuit()
            return response.status_code == 200
        except httpx.ConnectError:
            self._trip_circuit()
            return False
        except Exception:
            return False
