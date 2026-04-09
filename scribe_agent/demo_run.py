"""Final demo script that triggers API generation and opens dashboard."""

from __future__ import annotations

import json
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

import requests


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _wait_for_api(url: str, timeout: int = 30) -> bool:
    for _ in range(timeout):
        try:
            response = requests.get(url, timeout=5)
            if response.status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(1)
    return False


def main() -> None:
    root = Path(__file__).resolve().parent

    print("Researcher Agent complete")
    researcher_data = _load(root / "inputs" / "researcher_output.json")

    print("Compliance Agent complete")
    compliance_data = _load(root / "inputs" / "compliance_output.json")

    print("Scribe Agent generating STR")
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--port", "8000"],
        cwd=str(root),
    )

    try:
        if not _wait_for_api("http://127.0.0.1:8000/health"):
            raise RuntimeError("API failed to start.")

        response = requests.post(
            "http://127.0.0.1:8000/generate-report",
            json={"researcher_data": researcher_data, "compliance_data": compliance_data},
            timeout=300,
        )
        response.raise_for_status()

        print("STR generated successfully")

        subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", "dashboard/app.py", "--server.port", "8501"],
            cwd=str(root),
        )
        webbrowser.open("http://127.0.0.1:8501")
        print("Dashboard opened at http://127.0.0.1:8501")
        print("Press Ctrl+C to stop the API process.")

        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
