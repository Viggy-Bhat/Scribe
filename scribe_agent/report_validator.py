"""Validation and auto-repair guardrails for generated SAR reports."""

from __future__ import annotations

from dataclasses import dataclass
import re


REQUIRED_SECTIONS = [
    "Case Metadata",
    "Customer Profile",
    "Investigation Summary",
    "Evidence Collected",
    "Risk Score Assessment",
    "Verdict Recommendation",
    "Investigation Timeline",
    "Final Compliance Recommendation",
]


@dataclass(slots=True)
class ValidationResult:
    is_valid: bool
    missing_sections: list[str]


def validate_report_structure(report_markdown: str) -> ValidationResult:
    """Ensure the generated markdown contains all mandatory compliance sections."""

    lowered = report_markdown.lower()
    missing: list[str] = []

    for section in REQUIRED_SECTIONS:
        if f"## {section}".lower() not in lowered:
            missing.append(section)

    return ValidationResult(is_valid=len(missing) == 0, missing_sections=missing)


def normalize_report_markdown(report_markdown: str) -> str:
    """Convert common model output variants into a strict markdown section layout.

    Gemma may emit numbered headings, bold headings, or fenced markdown blocks.
    This normalizer rewrites those variants to exact '## <Section Name>' headings
    so the validator can accept otherwise valid reports without unnecessary repairs.
    """

    text = report_markdown.replace("```markdown", "").replace("```", "").strip()
    canonical_sections = {
        "case metadata": "## Case Metadata",
        "customer profile": "## Customer Profile",
        "investigation summary": "## Investigation Summary",
        "evidence collected": "## Evidence Collected",
        "transaction details": "## Transaction Details",
        "device risk signals": "## Device Risk Signals",
        "login activity": "## Login Activity",
        "regulatory risk analysis": "## Regulatory Risk Analysis",
        "risk score assessment": "## Risk Score Assessment",
        "verdict recommendation": "## Verdict Recommendation",
        "investigation timeline": "## Investigation Timeline",
        "final compliance recommendation": "## Final Compliance Recommendation",
    }

    normalized_lines: list[str] = []
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            normalized_lines.append("")
            continue

        candidate = stripped.lower()
        candidate = re.sub(r"^#+\s*", "", candidate)
        candidate = re.sub(r"^\d+\.\s*", "", candidate)
        candidate = re.sub(r"^[-*+]\s*", "", candidate)
        candidate = candidate.replace("**", "").strip().rstrip(":")

        if candidate in canonical_sections:
            normalized_lines.append(canonical_sections[candidate])
            continue

        if any(candidate.startswith(section) for section in canonical_sections):
            for section, heading in canonical_sections.items():
                if candidate.startswith(section):
                    normalized_lines.append(heading)
                    break
            continue

        normalized_lines.append(raw_line.rstrip())

    return "\n".join(normalized_lines).strip()


def build_repair_prompt(original_prompt: str, current_report: str, missing_sections: list[str]) -> str:
    """Create a deterministic repair prompt for missing report sections."""

    missing_text = ", ".join(missing_sections)
    return (
        f"{original_prompt}\n\n"
        "The previous report was invalid because it missed required sections.\n"
        f"Missing sections: {missing_text}\n\n"
        "Rewrite the report in markdown and include all required sections exactly once as '## <Section Name>'.\n"
        "Do not add code fences.\n\n"
        "Previous invalid report:\n"
        f"{current_report}"
    )
