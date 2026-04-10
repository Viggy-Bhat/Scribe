"""Configuration management for the Scribe Agent service."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
import os


PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(slots=True)
class Settings:
    """Runtime settings loaded from environment variables."""

    project_root: Path = PROJECT_ROOT
    researcher_input_path: Path = project_root / "inputs" / "researcher_output.json"
    compliance_input_path: Path = project_root / "inputs" / "compliance_output.json"
    prompt_template_path: Path = project_root / "prompts" / "scribe_master_prompt.txt"
    reports_output_dir: Path = project_root / "reports"
    output_markdown_path: Path = project_root / "outputs" / "sar_report.md"
    output_json_path: Path = project_root / "outputs" / "sar_report.json"
    output_pdf_path: Path = project_root / "outputs" / "sar_report.pdf"
    sqlite_db_path: Path = project_root / "database" / "reports.db"

    llm_model: str = os.getenv("OLLAMA_MODEL", os.getenv("LLM_MODEL", "gemma3"))
    ollama_host: str = os.getenv("OLLAMA_URL", os.getenv("OLLAMA_HOST", "http://localhost:11434"))
    ollama_timeout_seconds: float = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))
    ollama_temperature: float = float(os.getenv("OLLAMA_TEMPERATURE", "0.15"))
    ollama_top_p: float = float(os.getenv("OLLAMA_TOP_P", "0.9"))
    ollama_context: int = int(os.getenv("OLLAMA_CONTEXT", "8192"))
    ollama_retries: int = int(os.getenv("OLLAMA_RETRIES", "3"))
    ollama_backoff_base_seconds: float = float(os.getenv("OLLAMA_BACKOFF_BASE_SECONDS", "1.0"))
    allow_mock_llm: bool = os.getenv("ALLOW_MOCK_LLM", "true").lower() == "true"
    generate_pdf: bool = os.getenv("GENERATE_PDF", "false").lower() == "true"
    max_validation_repairs: int = int(os.getenv("MAX_VALIDATION_REPAIRS", "1"))

    log_level: str = os.getenv("LOG_LEVEL", "INFO")


def get_settings() -> Settings:
    """Return a settings object for dependency injection."""

    return Settings()
