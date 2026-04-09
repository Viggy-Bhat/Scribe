"""Pydantic schemas for Scribe Agent inputs and outputs."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Customer(BaseModel):
    customer_id: str
    name: str
    country: str
    kyc_status: str


class Transaction(BaseModel):
    tx_id: str
    amount: float
    currency: str
    timestamp: datetime
    destination_country: str
    transaction_type: str


class LoginEvent(BaseModel):
    ip: str
    location: str
    timestamp: datetime


class DeviceData(BaseModel):
    device_id: str
    device_risk_score: float = Field(ge=0.0, le=1.0)


class InvestigationCase(BaseModel):
    model_config = ConfigDict(extra="ignore")

    case_id: str
    customer: Customer
    transactions: list[Transaction]
    login_events: list[LoginEvent] = Field(default_factory=list)
    device_data: DeviceData | None = None
    case_annotations: list[str] = Field(default_factory=list)
    risk_score: float = Field(ge=0.0, le=1.0)
    regulatory_flags: list[str] = Field(default_factory=list)
    compliance_reasoning: str
    verdict_recommendation: str


class GenerateReportRequest(BaseModel):
    researcher_data: dict[str, Any]
    compliance_data: dict[str, Any]


class GenerateReportResponse(BaseModel):
    case_id: str
    report_markdown: str
    risk_score: float
    verdict: str
    timeline: list[dict[str, str]]
    validation_status: str
