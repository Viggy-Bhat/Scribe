"""Entrypoint for local execution and FastAPI service."""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException

from config import get_settings
from schemas import GenerateReportRequest, GenerateReportResponse
from scribe_agent import ScribeAgent
from utils.structured_logging import configure_structured_logging


settings = get_settings()
configure_structured_logging(settings.log_level)

app = FastAPI(title="Scribe Agent API", version="1.0.0")
agent = ScribeAgent(settings=settings)


@app.get("/health")
def health() -> dict[str, str]:
    """Service health endpoint for local Ollama and SQLite diagnostics."""

    return agent.health_status()


@app.get("/metrics")
def metrics() -> dict:
    """Operational metrics endpoint."""

    return agent.get_metrics()


@app.post("/generate-report", response_model=GenerateReportResponse)
def generate_report(payload: GenerateReportRequest) -> GenerateReportResponse:
    """Generate STR report from upstream agent outputs."""

    try:
        result = agent.run(
            researcher_data=payload.researcher_data,
            compliance_data=payload.compliance_data,
        )
        agent.persist_reports(
            result["report_markdown"],
            result["report_json"],
            generation_latency=result["generation_latency"],
            validation_status=result["validation_status"],
            fallback_used=result["fallback_used"],
        )
        case = result["case"]
        return GenerateReportResponse(
            case_id=case.case_id,
            pdf_file_name=f"{case.case_id}_sar_report.pdf",
            risk_score=case.risk_score,
            verdict=case.verdict_recommendation,
            timeline=result["timeline"],
            validation_status=result["validation_status"],
        )
    except Exception as exc:  # pragma: no cover - API guardrail
        logging.exception("Failed to generate report")
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def run_local() -> None:
    """Run local file-based report generation workflow."""

    result = agent.run_from_default_files()
    case = result["case"]
    logging.info(
        "Report generated for case_id=%s with risk_score=%.2f verdict=%s and persisted to files/db",
        case.case_id,
        case.risk_score,
        case.verdict_recommendation,
    )


if __name__ == "__main__":
    run_local()
