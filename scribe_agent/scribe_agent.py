"""Core orchestration logic for the Scribe Agent."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
import time
import sqlite3
from typing import Any

from config import Settings
from prompt_builder import build_full_prompt, build_user_payload, load_prompt_template
from sar_generator import SARGenerator
from schemas import InvestigationCase
from utils.report_formatter import (
    generate_json_report,
    generate_markdown_report,
    normalize_report_structure,
    validate_report_structure,
)
from utils.pdf_generator import generate_pdf_from_markdown
from utils.structured_logging import log_event
from utils.timeline_builder import build_timeline


class ScribeAgent:
    """Consumes investigation and compliance payloads and emits STR outputs."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.logger = logging.getLogger(__name__)
        self.generator = SARGenerator(
            model=settings.llm_model,
            host=settings.ollama_host,
            timeout_seconds=settings.ollama_timeout_seconds,
            temperature=settings.ollama_temperature,
            top_p=settings.ollama_top_p,
            num_ctx=settings.ollama_context,
            retries=settings.ollama_retries,
            backoff_base_seconds=settings.ollama_backoff_base_seconds,
            allow_mock_llm=settings.allow_mock_llm,
        )
        self._ensure_database()

    def _ensure_database(self) -> None:
        """Create report database and table if needed."""

        self.settings.sqlite_db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.settings.sqlite_db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    case_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    risk_score REAL NOT NULL,
                    verdict TEXT NOT NULL,
                    report_version TEXT NOT NULL DEFAULT 'v1.0',
                    model_name TEXT NOT NULL DEFAULT 'unknown',
                    generation_latency REAL NOT NULL DEFAULT 0,
                    validation_status TEXT NOT NULL DEFAULT 'VALID',
                    fallback_used INTEGER NOT NULL DEFAULT 0,
                    report_markdown TEXT NOT NULL,
                    report_json TEXT NOT NULL
                )
                """
            )

            existing_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(reports)").fetchall()
            }
            migrations: list[tuple[str, str]] = [
                ("report_version", "ALTER TABLE reports ADD COLUMN report_version TEXT NOT NULL DEFAULT 'v1.0'"),
                ("model_name", "ALTER TABLE reports ADD COLUMN model_name TEXT NOT NULL DEFAULT 'unknown'"),
                ("generation_latency", "ALTER TABLE reports ADD COLUMN generation_latency REAL NOT NULL DEFAULT 0"),
                ("validation_status", "ALTER TABLE reports ADD COLUMN validation_status TEXT NOT NULL DEFAULT 'VALID'"),
                ("fallback_used", "ALTER TABLE reports ADD COLUMN fallback_used INTEGER NOT NULL DEFAULT 0"),
            ]
            for column_name, ddl in migrations:
                if column_name not in existing_columns:
                    connection.execute(ddl)

            connection.commit()

    def load_json_file(self, file_path: Path) -> dict[str, Any]:
        """Read and decode a JSON file."""

        self.logger.info("Loading JSON file: %s", file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"Input file does not exist: {file_path}")

        with file_path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def load_default_inputs(self) -> tuple[dict[str, Any], dict[str, Any]]:
        """Load researcher and compliance payloads from configured default paths."""

        researcher_data = self.load_json_file(self.settings.researcher_input_path)
        compliance_data = self.load_json_file(self.settings.compliance_input_path)
        return researcher_data, compliance_data

    def merge_payloads(self, researcher_data: dict[str, Any], compliance_data: dict[str, Any]) -> dict[str, Any]:
        """Deep-merge two payloads with compliance values taking precedence."""

        self.logger.info("Merging researcher and compliance payloads.")
        return self._deep_merge(researcher_data, compliance_data)

    def _deep_merge(self, left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
        merged = dict(left)
        for key, value in right.items():
            if key in merged and isinstance(merged[key], Mapping) and isinstance(value, Mapping):
                merged[key] = self._deep_merge(dict(merged[key]), dict(value))
            else:
                merged[key] = value
        return merged

    def validate_case(self, merged_payload: dict[str, Any]) -> InvestigationCase:
        """Validate merged payload against required schema contract."""

        self.logger.info("Validating merged payload with Pydantic schemas.")
        return InvestigationCase.model_validate(merged_payload)

    def run(self, researcher_data: dict[str, Any], compliance_data: dict[str, Any]) -> dict[str, Any]:
        """Generate report content from provided upstream payloads."""

        started = time.perf_counter()
        log_event(self.logger, "investigation_started")

        merged_payload = self.merge_payloads(researcher_data, compliance_data)
        case = self.validate_case(merged_payload)

        self.logger.info("Building investigation timeline.")
        timeline = build_timeline(case.transactions, case.login_events)
        timeline_view = [
            {
                "time": datetime.fromisoformat(item["timestamp"]).strftime("%H:%M"),
                "event": item["description"],
            }
            for item in timeline
        ]

        self.logger.info("Constructing prompts for LLM generation.")
        prompt_template = load_prompt_template(self.settings.prompt_template_path)
        user_payload = build_user_payload(case, timeline)
        full_prompt = build_full_prompt(prompt_template, user_payload)
        log_event(self.logger, "prompt_generated", case_id=case.case_id)

        self.logger.info("Requesting local LLM STR narrative.")
        log_event(self.logger, "ollama_call_started", case_id=case.case_id, model=self.settings.llm_model)
        llm_report_text, used_fallback = self.generator.generate_report_text(full_prompt)
        log_event(self.logger, "ollama_call_completed", case_id=case.case_id, fallback_used=used_fallback)

        llm_fields = normalize_report_structure(llm_report_text)
        if used_fallback:
            validation_status = "MODEL_FAILURE_FALLBACK"
        else:
            validation_status = "VALID"

        self.logger.info("Post-processing markdown and JSON reports.")
        markdown_report = generate_markdown_report(case, timeline, llm_fields)
        validation = validate_report_structure(markdown_report)
        if not validation.is_valid and not used_fallback:
            validation_status = "REQUIRES_HUMAN_REVIEW"
            repair_prompt = (
                f"{full_prompt}\n\n"
                "The previous JSON response did not produce a valid final report.\n"
                f"Missing sections in the final report: {', '.join(validation.missing_sections)}\n"
                "Return only the four JSON narrative fields again.\n"
                "Do not include markdown headings or code fences.\n"
            )
            repaired_text, repair_fallback = self.generator.generate_report_text(repair_prompt)
            repaired_fields = normalize_report_structure(repaired_text)
            repaired_report = generate_markdown_report(case, timeline, repaired_fields)
            repaired_validation = validate_report_structure(repaired_report)
            if repaired_validation.is_valid and not repair_fallback:
                llm_fields = repaired_fields
                markdown_report = repaired_report
                validation = repaired_validation
                validation_status = "AUTO_REPAIRED"
            elif repaired_validation.is_valid:
                llm_fields = repaired_fields
                markdown_report = repaired_report
                validation = repaired_validation
                validation_status = "MODEL_FAILURE_FALLBACK"
        elif validation.is_valid and validation_status != "MODEL_FAILURE_FALLBACK":
            validation_status = "VALID"

        json_report = generate_json_report(case, timeline, llm_fields)
        generation_latency = round(time.perf_counter() - started, 4)
        log_event(self.logger, "report_generated", case_id=case.case_id, latency=generation_latency)

        return {
            "case": case,
            "timeline": timeline_view,
            "timeline_raw": timeline,
            "generation_latency": generation_latency,
            "validation_status": validation_status,
            "fallback_used": used_fallback,
            "report_markdown": markdown_report,
            "report_json": json_report,
        }

    def persist_reports(
        self,
        markdown_report: str,
        json_report: dict[str, Any],
        generation_latency: float,
        validation_status: str,
        fallback_used: bool,
    ) -> None:
        """Persist report artifacts to configured output files."""

        case_id = str(json_report["case_id"])
        reports_dir = self.settings.reports_output_dir
        reports_dir.mkdir(parents=True, exist_ok=True)

        report_path = reports_dir / f"{case_id}_sar_report.md"
        pdf_path = reports_dir / f"{case_id}_sar_report.pdf"

        self.logger.info("Persisting markdown report to %s", report_path)
        report_path.write_text(markdown_report, encoding="utf-8")

        self.logger.info("Generating PDF report to %s", pdf_path)
        generate_pdf_from_markdown(report_path, pdf_path)

        self.logger.info("Persisting JSON report to %s", self.settings.output_json_path)
        self.settings.output_json_path.parent.mkdir(parents=True, exist_ok=True)
        self.settings.output_json_path.write_text(json.dumps(json_report, indent=2), encoding="utf-8")

        self.persist_report_to_db(
            case_id=case_id,
            risk_score=float(json_report["risk_score"]),
            verdict=str(json_report["verdict_recommendation"]),
            report_version="v2.0",
            model_name=self.settings.llm_model,
            generation_latency=generation_latency,
            validation_status=validation_status,
            fallback_used=fallback_used,
            report_markdown=markdown_report,
            report_json=json.dumps(json_report),
        )
        log_event(
            self.logger,
            "report_saved",
            case_id=str(json_report["case_id"]),
            validation_status=validation_status,
            generation_latency=generation_latency,
        )

    def persist_report_to_db(
        self,
        case_id: str,
        risk_score: float,
        verdict: str,
        report_version: str,
        model_name: str,
        generation_latency: float,
        validation_status: str,
        fallback_used: bool,
        report_markdown: str,
        report_json: str,
    ) -> None:
        """Persist generated report in SQLite for audit and retrieval."""

        created_at = datetime.now(timezone.utc).isoformat()
        self.logger.info("Persisting report to SQLite database: %s", self.settings.sqlite_db_path)
        with sqlite3.connect(self.settings.sqlite_db_path) as connection:
            connection.execute(
                """
                INSERT INTO reports (
                    case_id,
                    created_at,
                    risk_score,
                    verdict,
                    report_version,
                    model_name,
                    generation_latency,
                    validation_status,
                    fallback_used,
                    report_markdown,
                    report_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    case_id,
                    created_at,
                    risk_score,
                    verdict,
                    report_version,
                    model_name,
                    generation_latency,
                    validation_status,
                    int(fallback_used),
                    report_markdown,
                    report_json,
                ),
            )
            connection.commit()

    def run_from_default_files(self) -> dict[str, Any]:
        """Execute the full local workflow using files in the inputs directory."""

        researcher_data, compliance_data = self.load_default_inputs()
        result = self.run(researcher_data, compliance_data)
        self.persist_reports(
            result["report_markdown"],
            result["report_json"],
            generation_latency=result["generation_latency"],
            validation_status=result["validation_status"],
            fallback_used=result["fallback_used"],
        )
        return result

    def health_status(self) -> dict[str, str]:
        """Return service health snapshot for Ollama model and database."""

        llm_status = self.generator.get_health()
        database_state = "disconnected"
        try:
            with sqlite3.connect(self.settings.sqlite_db_path) as connection:
                connection.execute("SELECT 1")
            database_state = "connected"
        except sqlite3.Error:
            database_state = "disconnected"

        status = "ok" if llm_status["ollama"] == "connected" and database_state == "connected" else "degraded"
        return {
            "status": status,
            "ollama": llm_status["ollama"],
            "model": self.settings.llm_model if llm_status["model"] == "available" else f"{self.settings.llm_model} (missing)",
            "database": database_state,
        }

    def get_metrics(self) -> dict[str, Any]:
        """Return operational metrics for demo and production observability."""

        with sqlite3.connect(self.settings.sqlite_db_path) as connection:
            row = connection.execute(
                """
                SELECT
                    COUNT(*) AS reports_generated,
                    COALESCE(AVG(generation_latency), 0) AS avg_latency_seconds,
                    COALESCE(SUM(CASE WHEN fallback_used = 1 THEN 1 ELSE 0 END), 0) AS fallback_failures
                FROM reports
                """
            ).fetchone()

            verdict_rows = connection.execute(
                "SELECT verdict, COUNT(*) FROM reports GROUP BY verdict"
            ).fetchall()

        verdict_distribution = {str(item[0]): int(item[1]) for item in verdict_rows}
        return {
            "reports_generated": int(row[0]) if row else 0,
            "average_generation_latency": round(float(row[1]) if row else 0.0, 4),
            "avg_latency_seconds": round(float(row[1]) if row else 0.0, 4),
            "model": self.settings.llm_model,
            "model_name": self.settings.llm_model,
            "failures": int(row[2]) if row else 0,
            "ollama_request_failures": int(row[2]) if row else 0,
            "verdict_distribution": verdict_distribution,
            "process_inference_failures": self.generator.get_failure_count(),
        }
