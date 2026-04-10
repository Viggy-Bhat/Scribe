"""Formatting helpers for markdown and JSON STR output."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from schemas import InvestigationCase


REQUIRED_SECTIONS = [
    "Case Metadata",
    "Customer Profile",
    "Investigation Summary",
    "Evidence Collected",
    "Transaction Details",
    "Device Risk Signals",
    "Login Activity",
    "Regulatory Risk Analysis",
    "Risk Score Assessment",
    "Investigation Timeline",
    "Final Compliance Recommendation",
]


@dataclass(slots=True)
class ValidationResult:
    """Validation outcome for a generated SAR report."""

    is_valid: bool
    missing_sections: list[str]
    duplicate_sections: list[str]
    has_nested_headings: bool


def _format_ts(iso_ts: str) -> str:
    dt = datetime.fromisoformat(iso_ts)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _clean_section_text(value: str) -> str:
    """Remove stray markdown headings and repeated fences from model text."""

    cleaned_lines: list[str] = []
    for raw_line in value.replace("```markdown", "").replace("```", "").splitlines():
        stripped = raw_line.strip()
        if not stripped:
            cleaned_lines.append("")
            continue
        stripped = re.sub(r"^#{1,6}\s*", "", stripped)
        stripped = re.sub(r"^\d+\.\s*", "", stripped)
        stripped = re.sub(r"^[-*+]\s*", "", stripped)
        cleaned_lines.append(stripped.rstrip())
    return "\n".join(cleaned_lines).strip()


def _extract_json_object(report_text: str) -> dict[str, str] | None:
    """Attempt to parse a JSON object from model output."""

    stripped = report_text.replace("```json", "").replace("```", "").strip()
    candidates = [stripped]

    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(stripped[start : end + 1])

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue

        if isinstance(parsed, dict):
            return {str(key): str(value).strip() for key, value in parsed.items()}

    return None


def _extract_markdown_section(report_text: str, section_title: str) -> str | None:
    """Extract markdown section body for a specific section title."""

    pattern = rf"^##\s+{re.escape(section_title)}\s*$"
    lines = report_text.splitlines()
    start_index = None
    for index, line in enumerate(lines):
        if re.match(pattern, line.strip(), flags=re.IGNORECASE):
            start_index = index + 1
            break

    if start_index is None:
        return None

    collected: list[str] = []
    for line in lines[start_index:]:
        if line.strip().startswith("## "):
            break
        collected.append(line)

    text = _clean_section_text("\n".join(collected))
    return text or None


def normalize_report_structure(report_text: str) -> dict[str, str]:
    """Normalize model output into structured narrative fields.

    The model is expected to return JSON-only narrative content. This function
    tolerates malformed markdown, duplicated headings, and fenced output by
    extracting the narrative fields used by the deterministic template.
    Missing fields are replaced with rule-based fallback text.
    """

    parsed = _extract_json_object(report_text)
    cleaned_text = _clean_section_text(report_text)
    section_summary = _extract_markdown_section(report_text, "Investigation Summary")
    section_evidence = _extract_markdown_section(report_text, "Evidence Collected")
    section_regulatory = _extract_markdown_section(report_text, "Regulatory Risk Analysis")
    section_recommendation = _extract_markdown_section(report_text, "Final Compliance Recommendation")

    def field(*names: str, fallback: str) -> str:
        section_map = {
            "investigation_summary": section_summary,
            "evidence_explanation": section_evidence,
            "regulatory_risk_analysis": section_regulatory,
            "final_compliance_recommendation": section_recommendation,
        }
        for name in names:
            section_value = section_map.get(name)
            if section_value:
                return section_value

        if parsed:
            for name in names:
                value = parsed.get(name)
                if value:
                    return _clean_section_text(value)
        return fallback

    return {
        "investigation_summary": field(
            "investigation_summary",
            "summary",
            fallback=(
                cleaned_text.split("\n", 1)[0] if cleaned_text else "Suspicious activity was identified from the available evidence."
            ),
        ),
        "evidence_explanation": field(
            "evidence_explanation",
            "evidence",
            fallback="Evidence signals are summarized from the investigator and compliance payloads.",
        ),
        "regulatory_risk_analysis": field(
            "regulatory_risk_analysis",
            "risk_analysis",
            fallback="Regulatory flags and compliance reasoning indicate elevated AML risk.",
        ),
        "final_compliance_recommendation": field(
            "final_compliance_recommendation",
            "recommendation",
            fallback="Escalate for human compliance review and FIU-IND filing assessment.",
        ),
    }


def _count_heading(report_text: str, heading: str) -> int:
    pattern = rf"^##\s+{re.escape(heading)}\s*$"
    return len(re.findall(pattern, report_text, flags=re.MULTILINE))


def validate_report_structure(report_text: str) -> ValidationResult:
    """Validate the final markdown report structure and detect duplicates."""

    missing_sections = [section for section in REQUIRED_SECTIONS if _count_heading(report_text, section) != 1]
    duplicate_sections = [section for section in REQUIRED_SECTIONS if _count_heading(report_text, section) > 1]
    has_nested_headings = "## ##" in report_text or bool(re.search(r"^##\s+##\s+", report_text, flags=re.MULTILINE))
    is_valid = not missing_sections and not duplicate_sections and not has_nested_headings
    return ValidationResult(
        is_valid=is_valid,
        missing_sections=missing_sections,
        duplicate_sections=duplicate_sections,
        has_nested_headings=has_nested_headings,
    )


def generate_markdown_report(
    case: InvestigationCase,
    timeline: list[dict[str, str]],
    llm_fields: dict[str, str],
) -> str:
    """Create the final markdown report for analyst and regulator review."""

    tx_lines = [
        f"- {tx.tx_id} | {tx.currency} {tx.amount:,.2f} | {tx.destination_country} | {tx.transaction_type} | {tx.timestamp.isoformat()}"
        for tx in case.transactions
    ] or ["- No transactions provided"]

    login_lines = [
        f"- {event.timestamp.isoformat()} | {event.location} | {event.ip}"
        for event in case.login_events
    ] or ["- No login events provided"]

    timeline_lines = [f"- {_format_ts(item['timestamp'])}: {item['description']}" for item in timeline] or ["- Timeline unavailable"]

    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    investigation_summary = llm_fields.get(
        "investigation_summary",
        "Suspicious activity was identified from the available evidence.",
    )
    evidence_explanation = llm_fields.get(
        "evidence_explanation",
        "Evidence signals are summarized from the investigator and compliance payloads.",
    )
    regulatory_risk_analysis = llm_fields.get(
        "regulatory_risk_analysis",
        case.compliance_reasoning,
    )
    final_compliance_recommendation = llm_fields.get(
        "final_compliance_recommendation",
        case.verdict_recommendation,
    )
    evidence_lines = list(case.case_annotations) or ["No additional annotations provided"]

    report = "\n".join(
        [
            "# Suspicious Transaction Investigation Report",
            "",
            "## Case Metadata",
            f"Case ID: {case.case_id}",
            f"Report Timestamp: {generated_at}",
            f"Risk Score: {case.risk_score:.2f}",
            f"Verdict Recommendation: {case.verdict_recommendation}",
            "",
            "## Customer Profile",
            f"Customer Name: {case.customer.name}",
            f"Customer ID: {case.customer.customer_id}",
            f"Country: {case.customer.country}",
            f"KYC Status: {case.customer.kyc_status}",
            "",
            "## Investigation Summary",
            investigation_summary,
            "",
            "## Evidence Collected",
            evidence_explanation,
            *(f"- {item}" for item in evidence_lines),
            "",
            "## Transaction Details",
            *tx_lines,
            "",
            "## Device Risk Signals",
            (
                f"Device ID: {case.device_data.device_id} | Device Risk Score: {case.device_data.device_risk_score:.2f}"
                if case.device_data
                else "No device telemetry provided"
            ),
            "",
            "## Login Activity",
            *login_lines,
            "",
            "## Regulatory Risk Analysis",
            regulatory_risk_analysis,
            "",
            "## Risk Score Assessment",
            (
                "Critical risk"
                if case.risk_score >= 0.85
                else "Elevated risk"
                if case.risk_score >= 0.65
                else "Moderate/low risk"
            ),
            "",
            "## Investigation Timeline",
            *timeline_lines,
            "",
            "## Final Compliance Recommendation",
            final_compliance_recommendation,
            "",
        ]
    )

    return report


def generate_json_report(
    case: InvestigationCase,
    timeline: list[dict[str, str]],
    llm_fields: dict[str, str],
) -> dict:
    """Create machine-readable STR report output."""

    return {
        "case_id": case.case_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "case_metadata": {
            "risk_score": case.risk_score,
            "verdict_recommendation": case.verdict_recommendation,
            "regulatory_flags": case.regulatory_flags,
        },
        "customer_profile": case.customer.model_dump(),
        "investigation_summary": llm_fields.get("investigation_summary", ""),
        "evidence_explanation": llm_fields.get("evidence_explanation", ""),
        "regulatory_risk_analysis": llm_fields.get("regulatory_risk_analysis", case.compliance_reasoning),
        "final_compliance_recommendation": llm_fields.get(
            "final_compliance_recommendation",
            case.verdict_recommendation,
        ),
        "evidence_collected": case.case_annotations,
        "transaction_details": [tx.model_dump(mode="json") for tx in case.transactions],
        "device_risk_signals": case.device_data.model_dump() if case.device_data else None,
        "login_activity": [event.model_dump(mode="json") for event in case.login_events],
        "compliance_reasoning": case.compliance_reasoning,
        "risk_score_assessment": (
            "Critical risk"
            if case.risk_score >= 0.85
            else "Elevated risk"
            if case.risk_score >= 0.65
            else "Moderate/low risk"
        ),
        "verdict_recommendation": case.verdict_recommendation,
        "timeline": timeline,
        "risk_score": case.risk_score,
    }


def generate_pdf_report(markdown_report: str, output_path: Path) -> None:
    """Optionally render a simple PDF from markdown-like text for distribution."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(output_path), pagesize=A4)
    _, height = A4

    y = height - 40
    for raw_line in markdown_report.splitlines():
        line = raw_line.replace("#", "").strip()
        if not line:
            y -= 10
        else:
            pdf.drawString(40, y, line[:130])
            y -= 14

        if y < 40:
            pdf.showPage()
            y = height - 40

    pdf.save()
