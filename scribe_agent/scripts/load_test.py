"""Simple load test utility for the /generate-report endpoint."""

from __future__ import annotations

import argparse
import json
import random
import statistics
import time
from pathlib import Path

import requests


def _mutate_case(base_researcher: dict, index: int) -> dict:
    payload = json.loads(json.dumps(base_researcher))
    payload["case_id"] = f"CASE-LOAD-{index:04d}"
    for tx in payload.get("transactions", []):
        tx["amount"] = float(tx["amount"]) + random.randint(1000, 20000)
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Load test for Scribe /generate-report endpoint")
    parser.add_argument("--cases", type=int, default=20)
    parser.add_argument("--api-url", default="http://127.0.0.1:8000/generate-report")
    parser.add_argument("--researcher", default="inputs/researcher_output.json")
    parser.add_argument("--compliance", default="inputs/compliance_output.json")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    researcher_data = json.loads((root / args.researcher).read_text(encoding="utf-8"))
    compliance_data = json.loads((root / args.compliance).read_text(encoding="utf-8"))

    latencies: list[float] = []
    failures = 0

    for index in range(1, args.cases + 1):
        payload = {
            "researcher_data": _mutate_case(researcher_data, index),
            "compliance_data": compliance_data,
        }
        started = time.perf_counter()
        try:
            response = requests.post(args.api_url, json=payload, timeout=300)
            response.raise_for_status()
        except Exception:
            failures += 1
        finally:
            latencies.append(time.perf_counter() - started)

    avg_latency = statistics.mean(latencies) if latencies else 0
    p95_latency = statistics.quantiles(latencies, n=20)[-1] if len(latencies) >= 20 else max(latencies, default=0)

    print(
        json.dumps(
            {
                "cases": args.cases,
                "success": args.cases - failures,
                "failures": failures,
                "failure_rate": round((failures / args.cases) * 100, 2) if args.cases else 0,
                "avg_latency_seconds": round(avg_latency, 4),
                "p95_latency_seconds": round(p95_latency, 4),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
