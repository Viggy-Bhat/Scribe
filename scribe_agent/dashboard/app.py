"""Streamlit dashboard for visualizing Scribe Agent STR generation."""

from __future__ import annotations

import json
from pathlib import Path

import requests
import streamlit as st


API_URL_DEFAULT = "http://127.0.0.1:8000/generate-report"
REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports"


def _prepare_payload(uploaded: dict) -> dict:
    if "researcher_data" in uploaded and "compliance_data" in uploaded:
        return {
            "researcher_data": uploaded["researcher_data"],
            "compliance_data": uploaded["compliance_data"],
        }

    compliance_keys = {
        "risk_score",
        "regulatory_flags",
        "compliance_reasoning",
        "verdict_recommendation",
    }
    compliance_data = {k: uploaded[k] for k in compliance_keys if k in uploaded}
    researcher_data = {k: v for k, v in uploaded.items() if k not in compliance_keys}
    return {"researcher_data": researcher_data, "compliance_data": compliance_data}


def main() -> None:
    st.set_page_config(page_title="Scribe Agent Dashboard", layout="wide")
    st.title("Autonomous Financial Crime Investigation Dashboard")
    st.caption("Researcher -> Compliance -> Scribe (Gemma via Ollama)")

    api_url = st.text_input("Scribe API URL", value=API_URL_DEFAULT)
    uploaded_file = st.file_uploader("Upload investigation JSON", type=["json"])

    if uploaded_file is None:
        st.info("Upload a JSON file containing researcher/compliance payloads or a merged case payload.")
        return

    try:
        uploaded_payload = json.loads(uploaded_file.read().decode("utf-8"))
        request_payload = _prepare_payload(uploaded_payload)
    except Exception as exc:
        st.error(f"Invalid JSON payload: {exc}")
        return

    if st.button("Generate SAR Report"):
        with st.spinner("Calling Scribe Agent API..."):
            try:
                response = requests.post(api_url, json=request_payload, timeout=300)
                response.raise_for_status()
                data = response.json()
            except Exception as exc:
                st.error(f"API request failed: {exc}")
                return

        col1, col2, col3 = st.columns(3)
        col1.metric("Risk Score", f"{data.get('risk_score', 0):.2f}")
        col2.metric("Verdict", data.get("verdict", "UNKNOWN"))
        col3.metric("Validation", data.get("validation_status", "N/A"))

        st.subheader("Investigation Timeline")
        for event in data.get("timeline", []):
            st.markdown(f"- **{event.get('time', '--:--')}**: {event.get('event', '')}")

        st.subheader("Final Compliance Report")
        st.info("Report output format is PDF only.")

        pdf_file_name = data.get("pdf_file_name") or f"{data.get('case_id', 'case')}_sar_report.pdf"
        pdf_path = REPORTS_DIR / pdf_file_name
        if pdf_path.exists():
            pdf_bytes = pdf_path.read_bytes()
            st.download_button(
                "Download SAR PDF",
                pdf_bytes,
                file_name=pdf_file_name,
                mime="application/pdf",
            )
        else:
            st.warning(
                "PDF file was not found in the local reports folder. "
                "Ensure wkhtmltopdf is installed and the API has generated the PDF."
            )


if __name__ == "__main__":
    main()
