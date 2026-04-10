# Scribe: Autonomous Financial Crime Investigation Report System

Scribe is a local-first, modular STR/SAR report generation platform designed for financial crime investigation workflows.

It integrates three logical agents in a pipeline:

1. Researcher Agent: collects contextual evidence from synthetic/internal sources.
2. Regulatory Risk Assessor (Compliance Agent): computes AML risk and recommendation.
3. Scribe Agent: synthesizes evidence and compliance analysis into audit-ready STR/SAR reports using a local LLM via Ollama.

The implementation in this repository is production-oriented and demo-ready, with a FastAPI backend, SQLite persistence, Streamlit dashboard, PDF report generation, load testing utilities, and structured observability.

## Key Features

- Local inference only (no external inference APIs) via Ollama.
- Model target: Gemma family (default configured: gemma3).
- Deterministic report assembly in Python templates.
- Report normalization and structure validation guardrails.
- Auto-repair path and human-review status fallback.
- Versioned report persistence in SQLite.
- PDF-only final report output with no markdown file artifact.
- API endpoints for report generation, health, and metrics.
- Streamlit dashboard for visual demos.
- CLI demo scripts for end-to-end showcase.
- Structured JSON logging for operational tracing.

## Repository Structure

- scribe_agent/main.py: FastAPI application entrypoint.
- scribe_agent/scribe_agent.py: core orchestration pipeline.
- scribe_agent/local_llm.py: local Ollama client with retries.
- scribe_agent/sar_generator.py: LLM invocation abstraction.
- scribe_agent/prompt_builder.py: payload shaping and prompt construction.
- scribe_agent/report_validator.py: heading normalization and validation utilities.
- scribe_agent/utils/report_formatter.py: deterministic report template and JSON output builders.
- scribe_agent/utils/timeline_builder.py: chronological event timeline generation.
- scribe_agent/demo_pipeline.py: one-command terminal demo flow.
- scribe_agent/demo_run.py: full demo launcher (API + dashboard).
- scribe_agent/dashboard/app.py: Streamlit visualization app.
- scribe_agent/scripts/load_test.py: API load and latency test utility.
- scribe_agent/database/reports.db: SQLite report store.
- scribe_agent/prompts/scribe_master_prompt.txt: system prompt contract.
- scribe_agent/docker-compose.yml and scribe_agent/Dockerfile: containerized deployment setup.

## Architecture Overview

Synthetic Data + APIs
-> Researcher Agent (context builder)
-> Compliance Agent (risk scoring + regulatory reasoning)
-> Scribe Agent (local Gemma reasoning + deterministic templating)
-> STR/SAR report PDF + JSON
-> SQLite persistence + API retrieval/metrics
-> Streamlit dashboard demo

## Prerequisites

- Windows with Git Bash (or equivalent shell)
- Python 3.11+
- Ollama installed and running
- A local virtual environment at .venv (recommended)

## 1) Local Setup

From repository root:

```bash
cd /c/Users/Asus/OneDrive/Desktop/scribe
python -m venv .venv
source .venv/Scripts/activate
pip install -r scribe_agent/requirements.txt
```

Install PDF conversion dependency in the same environment:

```bash
pip install pdfkit markdown
```

Install wkhtmltopdf:

- Mac: `brew install wkhtmltopdf`
- Ubuntu: `sudo apt install wkhtmltopdf`
- Windows: download and install from https://wkhtmltopdf.org/downloads.html

Optional on Windows if not on PATH:

```bash
export WKHTMLTOPDF_PATH="/c/Program Files/wkhtmltopdf/bin/wkhtmltopdf.exe"
```

## 2) Ollama Setup

```bash
ollama --version
ollama pull gemma3
ollama list
```

If Ollama server is not already running:

```bash
ollama serve
```

## 3) Environment Configuration

The application reads settings from:

- scribe_agent/.env

Default critical values:

- OLLAMA_URL=http://localhost:11434
- OLLAMA_MODEL=gemma3
- OLLAMA_TEMPERATURE=0.15
- OLLAMA_TOP_P=0.9
- OLLAMA_CONTEXT=8192

## 4) Run the API

```bash
cd /c/Users/Asus/OneDrive/Desktop/scribe/scribe_agent
source /c/Users/Asus/OneDrive/Desktop/scribe/.venv/Scripts/activate
python -m uvicorn main:app --port 8000
```

Useful endpoints:

- GET /health
- GET /metrics
- POST /generate-report

## 5) Run Demo Pipeline

```bash
cd /c/Users/Asus/OneDrive/Desktop/scribe/scribe_agent
source /c/Users/Asus/OneDrive/Desktop/scribe/.venv/Scripts/activate
python demo_pipeline.py
```

Generated report artifacts:

- `scribe_agent/reports/CASE-xxxx_sar_report.pdf` (final compliance report)
- `scribe_agent/outputs/report.json` (structured report data)

## 6) Run Streamlit Dashboard

```bash
cd /c/Users/Asus/OneDrive/Desktop/scribe/scribe_agent
source /c/Users/Asus/OneDrive/Desktop/scribe/.venv/Scripts/activate
python -m streamlit run dashboard/app.py --server.port 8501
```

Dashboard URL:

- http://127.0.0.1:8501

## 7) Run Full Demo Launcher

```bash
cd /c/Users/Asus/OneDrive/Desktop/scribe/scribe_agent
source /c/Users/Asus/OneDrive/Desktop/scribe/.venv/Scripts/activate
python demo_run.py
```

## 8) Run Load Test

```bash
cd /c/Users/Asus/OneDrive/Desktop/scribe/scribe_agent
source /c/Users/Asus/OneDrive/Desktop/scribe/.venv/Scripts/activate
python scripts/load_test.py --cases 20
```

## Security and Compliance Notes

- Inference is local-only via Ollama; no external model API calls are required.
- Do not commit .env files or secret credentials.
- Do not commit API keys, tokens, or private certificates.
- SQLite stores generated reports and metadata; secure file permissions in production.
- Keep structured logs scrubbed of sensitive raw PII where required.

## Report Quality Guardrails

- Deterministic final report assembly in Python.
- Enforced section ordering and uniqueness.
- Validation checks for missing/duplicate/nested headings.
- Repair path and human-review fallback for invalid generations.

## Containerized Run (Optional)

From scribe_agent directory:

```bash
docker-compose up --build
```

Then use:

- API: http://127.0.0.1:8000
- Ollama: http://127.0.0.1:11434

## Current Status

- End-to-end local generation is operational.
- Health endpoint and metrics endpoint are operational.
- SQLite persistence is operational with report versioning and validation status tracking.
- Streamlit visualization is operational and downloads the PDF report.
- Reports are generated locally as PDF plus JSON, with no markdown file saved to disk.

## What The App Can Do

- Ingest researcher and compliance payloads from JSON.
- Validate and merge the payloads into a structured investigation case.
- Generate a timeline from transactions and login events.
- Build a compliance report using a local Ollama model.
- Validate report structure and auto-repair malformed generations when possible.
- Persist report metadata to SQLite for audit and metrics.
- Produce a styled PDF report and structured JSON output.
- Serve the workflow through a FastAPI endpoint and a Streamlit dashboard.
- Expose health and metrics endpoints for monitoring.
- Run a demo pipeline and load test script from the command line.

## License

Add your preferred project license file (e.g., MIT, Apache-2.0) before public distribution.
