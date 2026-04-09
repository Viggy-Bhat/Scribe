"""LLM interaction layer for generating STR narratives."""

from __future__ import annotations

import logging

from local_llm import LocalLLMClient


class SARGenerator:
    """Generate Suspicious Transaction Report content via LLM."""

    def __init__(
        self,
        model: str,
        host: str,
        timeout_seconds: float,
        temperature: float,
        top_p: float,
        num_ctx: int,
        retries: int,
        backoff_base_seconds: float,
        allow_mock_llm: bool = True,
    ) -> None:
        self.client = LocalLLMClient(host=host, model=model, timeout_seconds=timeout_seconds)
        self.temperature = temperature
        self.top_p = top_p
        self.num_ctx = num_ctx
        self.retries = retries
        self.backoff_base_seconds = backoff_base_seconds
        self.allow_mock_llm = allow_mock_llm
        self.request_failures = 0
        self.logger = logging.getLogger(__name__)

    def generate_report_text(self, full_prompt: str) -> tuple[str, bool]:
        """Return a narrative STR text from the local model endpoint."""

        try:
            text = self.client.generate_text(
                full_prompt,
                temperature=self.temperature,
                top_p=self.top_p,
                num_ctx=self.num_ctx,
                retries=self.retries,
                backoff_base_seconds=self.backoff_base_seconds,
            )
            return text, False
        except Exception as exc:
            self.request_failures += 1
            if not self.allow_mock_llm:
                raise
            self.logger.warning("Local LLM unavailable. Using deterministic fallback summary. error=%s", exc)
            return self._fallback_report(full_prompt), True

    def get_health(self) -> dict[str, str]:
        """Provide local model and Ollama health states for API diagnostics."""

        ollama_connected = self.client.check_service_health()
        model_available = self.client.check_model_available() if ollama_connected else False
        return {
            "ollama": "connected" if ollama_connected else "disconnected",
            "model": "available" if model_available else "missing",
        }

    def get_failure_count(self) -> int:
        """Return total local inference failures since process startup."""

        return self.request_failures

    def _fallback_report(self, _prompt: str) -> str:
        """Local deterministic output for environments without model access."""

        return (
            '{'
            '"investigation_summary": "Local fallback mode was used because the Ollama service was unavailable.", '
            '"evidence_explanation": "Evidence was ingested from upstream researcher and compliance payloads.", '
            '"regulatory_risk_analysis": "Use the provided compliance_reasoning and regulatory_flags as the authoritative basis.", '
            '"final_compliance_recommendation": "Escalate to human compliance review before filing action."'
            '}'
        )
