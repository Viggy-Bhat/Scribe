"""Build a chronological investigation timeline from events."""

from __future__ import annotations

from datetime import datetime

from schemas import LoginEvent, Transaction


def _to_iso(value: datetime) -> str:
    return value.isoformat()


def build_timeline(transactions: list[Transaction], login_events: list[LoginEvent]) -> list[dict[str, str]]:
    """Create a sorted list of timeline events from transactions and logins."""

    events: list[dict[str, str]] = []

    for login in login_events:
        events.append(
            {
                "timestamp": _to_iso(login.timestamp),
                "event_type": "login",
                "description": f"Login from {login.location} (IP: {login.ip})",
            }
        )

    for tx in transactions:
        amount_text = f"{tx.currency} {tx.amount:,.2f}"
        events.append(
            {
                "timestamp": _to_iso(tx.timestamp),
                "event_type": "transaction",
                "description": f"Transfer initiated: {tx.tx_id} {amount_text} to {tx.destination_country} via {tx.transaction_type}",
            }
        )

    events.sort(key=lambda item: datetime.fromisoformat(item["timestamp"]))
    return events
