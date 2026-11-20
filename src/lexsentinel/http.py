"""HTTP client for the BOE and CELLAR. At most four calls at once."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

import httpx

USER_AGENT = "LexSentinelEU/0.1 (portfolio; local)"
_RETRYABLE = frozenset({429, 503})


class HttpClient:
    def __init__(
        self,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 60.0,
        max_attempts: int = 4,
        max_connections: int = 4,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = httpx.Client(
            transport=transport,
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        )
        self._slots = threading.BoundedSemaphore(max_connections)
        self._max_attempts = max_attempts
        self._sleep = sleep

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> HttpClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def get(self, url: str, headers: dict[str, str] | None = None) -> httpx.Response:
        with self._slots:
            delay = 0.0
            response: httpx.Response | None = None
            for attempt in range(self._max_attempts):
                if delay:
                    self._sleep(delay)
                response = self._client.get(url, headers=headers)
                if response.status_code not in _RETRYABLE:
                    response.raise_for_status()
                    return response
                delay = min(8.0, 0.05 * (2**attempt))
            assert response is not None
            response.raise_for_status()
