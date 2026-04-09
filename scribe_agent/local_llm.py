"""Local model inference client for Ollama-hosted open-source models."""

from __future__ import annotations

import logging
import time
from typing import Any

import requests


class LocalLLMClient:
    """HTTP client for local Ollama inference endpoint."""

    def __init__(self, host: str, model: str, timeout_seconds: float = 120.0) -> None:
        self.host = host.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.logger = logging.getLogger(__name__)

    def generate_text(
        self,
        prompt: str,
        temperature: float = 0.15,
        top_p: float = 0.9,
        num_ctx: int = 8192,
        retries: int = 3,
        backoff_base_seconds: float = 1.0,
    ) -> str:
        """Generate text from a locally hosted model through Ollama.

        Uses exponential backoff for transient failures to improve local reliability.
        """

        endpoint = f"{self.host}/api/generate"
        body: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature,
                "top_p": top_p,
                "num_ctx": num_ctx,
            },
        }

        last_error: Exception | None = None
        for attempt in range(1, retries + 1):
            try:
                response = requests.post(endpoint, json=body, timeout=self.timeout_seconds)
                response.raise_for_status()

                payload = response.json()
                result = payload.get("response")
                if not result:
                    raise RuntimeError("Local LLM response is empty or malformed.")
                self.logger.info("Local LLM response received from model=%s", self.model)
                return result
            except (requests.RequestException, ValueError, RuntimeError) as exc:
                last_error = exc
                if attempt >= retries:
                    break
                sleep_seconds = backoff_base_seconds * (2 ** (attempt - 1))
                self.logger.warning(
                    "Ollama generate failed (attempt=%s/%s). Retrying in %.2fs. error=%s",
                    attempt,
                    retries,
                    sleep_seconds,
                    exc,
                )
                time.sleep(sleep_seconds)

        raise RuntimeError(f"Failed to generate text from local model '{self.model}': {last_error}")

    def check_service_health(self) -> bool:
        """Return True when Ollama service endpoint is reachable."""

        try:
            response = requests.get(self.host, timeout=5)
            return response.status_code < 500
        except requests.RequestException:
            return False

    def check_model_available(self) -> bool:
        """Return True when configured model is present in local Ollama registry."""

        try:
            response = requests.get(f"{self.host}/api/tags", timeout=10)
            response.raise_for_status()
            payload = response.json()
            models = payload.get("models", [])
            for item in models:
                name = str(item.get("name", ""))
                if name == self.model or name.startswith(f"{self.model}:"):
                    return True
            return False
        except (requests.RequestException, ValueError):
            return False
