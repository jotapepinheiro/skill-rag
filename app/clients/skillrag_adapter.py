from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx


class SkillRagAdapterError(RuntimeError):
    pass


@dataclass(frozen=True)
class SkillRagAdapterConfig:
    base_url: str = "http://localhost:8000"
    timeout_seconds: float = 20.0
    retries: int = 3
    backoff_seconds: float = 0.5


class SkillRagAdapter:
    """
    Adapter síncrono para integrar skills existentes com o serviço SkillRAG.
    """

    def __init__(self, config: SkillRagAdapterConfig | None = None) -> None:
        self.config = config or SkillRagAdapterConfig()

    def search(self, query: str, top_k: int = 5, source_types: list[str] | None = None) -> list[dict[str, Any]]:
        payload: dict[str, Any] = {"query": query, "top_k": top_k}
        if source_types:
            payload["source_types"] = source_types

        response = self._request("POST", "/v1/search", json=payload)
        data = response.json()
        return data.get("results", [])

    def ask(self, skill_id: str, query: str, top_k: int = 5) -> dict[str, Any]:
        payload = {"query": query, "top_k": top_k}
        response = self._request("POST", f"/v1/skills/{skill_id}/ask", json=payload)
        return response.json()

    def healthcheck(self) -> bool:
        response = self._request("GET", "/v1/health")
        return response.status_code == 200

    def _request(self, method: str, path: str, json: dict[str, Any] | None = None) -> httpx.Response:
        url = f"{self.config.base_url.rstrip('/')}{path}"
        max_attempts = max(1, self.config.retries)

        last_error: Exception | None = None

        for attempt in range(1, max_attempts + 1):
            try:
                with httpx.Client(timeout=self.config.timeout_seconds) as client:
                    response = client.request(method=method, url=url, json=json)

                # Retry só para falhas transitórias.
                if response.status_code >= 500 and attempt < max_attempts:
                    self._backoff(attempt)
                    continue

                response.raise_for_status()
                return response
            except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as exc:
                last_error = exc
                if not self._should_retry(exc) or attempt >= max_attempts:
                    break
                self._backoff(attempt)

        raise SkillRagAdapterError(
            f"Falha ao chamar SkillRAG em {method} {path}: {last_error}"
        ) from last_error

    def _should_retry(self, error: Exception) -> bool:
        if isinstance(error, (httpx.TimeoutException, httpx.NetworkError)):
            return True
        if isinstance(error, httpx.HTTPStatusError):
            status = error.response.status_code
            return status >= 500
        return False

    def _backoff(self, attempt: int) -> None:
        delay = self.config.backoff_seconds * (2 ** (attempt - 1))
        time.sleep(delay)
