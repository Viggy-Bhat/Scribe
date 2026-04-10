"""Prompt loading and payload construction for STR generation."""

from __future__ import annotations

import json
from pathlib import Path
from collections import Counter

from schemas import InvestigationCase


MAX_TRANSACTIONS = 50
MAX_LOGIN_EVENTS = 30
MAX_ANNOTATIONS = 20


def load_prompt_template(prompt_path: Path) -> str:
    """Read the master prompt from disk."""

    if not prompt_path.exists():
        raise FileNotFoundError(f"Prompt template not found: {prompt_path}")
    return prompt_path.read_text(encoding="utf-8")


def build_full_prompt(template: str, payload_json: str) -> str:
    """Construct a single prompt for local instruction models.

    The model is asked to return only narrative field content as JSON so the
    Python formatter can assemble the final report deterministically.
    """

    return (
        f"{template.strip()}\n\n"
        "### Investigation Payload\n"
        f"{payload_json}\n\n"
        "### Output Rules\n"
        "- Return markdown only.\n"
        "- Do not include draft notes, reasoning steps, or alternate versions.\n"
        "- Use this exact section order and include each section once: Case Metadata, Customer Profile, Investigation Summary, Evidence Collected, Transaction Details, Device Risk Signals, Login Activity, Regulatory Risk Analysis, Risk Score Assessment, Verdict Recommendation, Investigation Timeline, Final Compliance Recommendation.\n"
        "- Do not invent facts beyond the payload."
    )


def _summarize_transactions(case: InvestigationCase) -> dict:
    tx_list = [tx.model_dump(mode="json") for tx in case.transactions]
    if len(tx_list) <= MAX_TRANSACTIONS:
        return {
            "count": len(tx_list),
            "truncated": False,
            "items": tx_list,
        }

    top_by_amount = sorted(tx_list, key=lambda item: float(item["amount"]), reverse=True)[:MAX_TRANSACTIONS]
    destination_counts = Counter(str(item["destination_country"]) for item in tx_list)
    return {
        "count": len(tx_list),
        "truncated": True,
        "items": top_by_amount,
        "summary": {
            "top_destination_countries": destination_counts.most_common(5),
            "truncation_policy": "Top transactions by amount retained",
        },
    }


def _summarize_logins(case: InvestigationCase) -> dict:
    login_list = [event.model_dump(mode="json") for event in case.login_events]
    if len(login_list) <= MAX_LOGIN_EVENTS:
        return {
            "count": len(login_list),
            "truncated": False,
            "items": login_list,
        }

    recent = sorted(login_list, key=lambda item: item["timestamp"], reverse=True)[:MAX_LOGIN_EVENTS]
    location_counts = Counter(str(item["location"]) for item in login_list)
    return {
        "count": len(login_list),
        "truncated": True,
        "items": recent,
        "summary": {
            "top_locations": location_counts.most_common(5),
            "truncation_policy": "Most recent login events retained",
        },
    }


def _summarize_annotations(case: InvestigationCase) -> dict:
    annotations = list(case.case_annotations)
    if len(annotations) <= MAX_ANNOTATIONS:
        return {"count": len(annotations), "truncated": False, "items": annotations}
    return {
        "count": len(annotations),
        "truncated": True,
        "items": annotations[:MAX_ANNOTATIONS],
        "summary": "Additional annotations were omitted to fit model context.",
    }


def build_user_payload(case: InvestigationCase, timeline: list[dict[str, str]]) -> str:
    """Serialize case evidence into a deterministic and size-aware JSON payload for the LLM."""

    payload = {
        "case_id": case.case_id,
        "customer": case.customer.model_dump(),
        "transactions": _summarize_transactions(case),
        "login_events": _summarize_logins(case),
        "device_data": case.device_data.model_dump() if case.device_data else None,
        "case_annotations": _summarize_annotations(case),
        "risk_score": case.risk_score,
        "regulatory_flags": case.regulatory_flags,
        "compliance_reasoning": case.compliance_reasoning,
        "verdict_recommendation": case.verdict_recommendation,
        "timeline": {
            "count": len(timeline),
            "truncated": len(timeline) > 80,
            "items": timeline[:80],
        },
    }
    return json.dumps(payload, indent=2)
