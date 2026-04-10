"""Markdown to styled PDF conversion utilities using pdfkit + wkhtmltopdf."""

from __future__ import annotations

from pathlib import Path
import os
import re

import markdown
import pdfkit


def _normalize_wkhtmltopdf_path(path_value: str) -> str:
    """Convert Git Bash style /c/... paths into Windows C:/... paths."""

    value = path_value.strip().strip('"').strip("'")
    if re.match(r"^/[a-zA-Z]/", value):
        drive = value[1].upper()
        remainder = value[2:]
        return f"{drive}:{remainder}"
    return value


def _extract_case_metadata_block(md_content: str) -> str:
    """Extract the Case Metadata section for highlighted PDF rendering."""

    lines = md_content.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.strip().lower() == "## case metadata":
            start = index + 1
            break
    if start is None:
        return ""

    collected: list[str] = []
    for line in lines[start:]:
        if line.strip().startswith("## "):
            break
        if line.strip():
            collected.append(line.strip().lstrip("- "))

    if not collected:
        return ""

    return "<br/>".join(collected)


def _format_timeline_as_table(html_content: str) -> str:
    """Convert markdown bullet timeline lines into a table-like HTML block."""

    pattern = re.compile(r"(<h2>Investigation Timeline</h2>\s*<ul>(.*?)</ul>)", re.DOTALL)
    match = pattern.search(html_content)
    if not match:
        return html_content

    raw_list = match.group(2)
    items = re.findall(r"<li>(.*?)</li>", raw_list, flags=re.DOTALL)
    rows = []
    for item in items:
        parts = item.split(":", 1)
        time_value = parts[0].strip() if parts else ""
        event_value = parts[1].strip() if len(parts) > 1 else item.strip()
        rows.append(f"<tr><td>{time_value}</td><td>{event_value}</td></tr>")

    table_html = (
        "<table>"
        "<thead><tr><th>Time</th><th>Event</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table>"
    )

    return html_content.replace(match.group(1), f"<h2>Investigation Timeline</h2>{table_html}")


def _render_pdf(md_content: str, output_pdf_path: str | Path) -> None:
    """Render a styled PDF from markdown text content."""

    pdf_path = Path(output_pdf_path)

    html_content = markdown.markdown(md_content)
    html_content = _format_timeline_as_table(html_content)
    metadata_block = _extract_case_metadata_block(md_content)

    styled_html = f"""
<html>
<head>
    <meta charset=\"utf-8\" />
    <style>
        body {{
            font-family: Arial, sans-serif;
            margin: 28px 34px;
            line-height: 1.55;
            color: #222;
        }}
        .bank-header {{
            border-bottom: 3px solid #0a3d62;
            padding-bottom: 8px;
            margin-bottom: 18px;
            font-size: 13px;
            color: #0a3d62;
            font-weight: 700;
            letter-spacing: 0.4px;
        }}
        h1 {{
            margin: 0 0 8px 0;
            color: #101820;
            font-size: 28px;
        }}
        h2 {{
            margin-top: 20px;
            border-bottom: 2px solid #e7e7e7;
            padding-bottom: 4px;
            color: #1a1a1a;
        }}
        .meta-box {{
            background: #f8fafc;
            border: 1px solid #d9e2ec;
            border-left: 5px solid #0a3d62;
            border-radius: 4px;
            padding: 12px 14px;
            margin: 12px 0 14px;
            font-size: 13px;
        }}
        table {{
            border-collapse: collapse;
            width: 100%;
            margin-top: 8px;
        }}
        table, th, td {{
            border: 1px solid #d0d7de;
        }}
        th, td {{
            padding: 8px;
            text-align: left;
            font-size: 12px;
            vertical-align: top;
        }}
        th {{
            background: #eef4f9;
        }}
        ul {{
            margin-top: 6px;
        }}
    </style>
</head>
<body>
    <div class=\"bank-header\">BANK COMPLIANCE REPORTING | AML / CFT CONTROL UNIT</div>
    <h1>Suspicious Transaction Investigation Report</h1>
    <div class=\"meta-box\">{metadata_block}</div>
    {html_content}
</body>
</html>
"""

    wkhtmltopdf_path = os.getenv("WKHTMLTOPDF_PATH")
    configuration = None
    if wkhtmltopdf_path:
        configuration = pdfkit.configuration(wkhtmltopdf=_normalize_wkhtmltopdf_path(wkhtmltopdf_path))

    try:
        pdfkit.from_string(styled_html, str(pdf_path), configuration=configuration)
    except OSError as exc:
        raise RuntimeError(
            "wkhtmltopdf is required for PDF generation. Install it from https://wkhtmltopdf.org/downloads.html "
            "or set WKHTMLTOPDF_PATH to the executable path."
        ) from exc


def generate_pdf_from_markdown(md_file_path: str | Path, output_pdf_path: str | Path) -> None:
    """Generate a PDF from a markdown file path."""

    md_path = Path(md_file_path)
    with md_path.open("r", encoding="utf-8") as handle:
        md_content = handle.read()
    _render_pdf(md_content, output_pdf_path)


def generate_pdf_from_markdown_text(md_content: str, output_pdf_path: str | Path) -> None:
    """Generate a PDF directly from markdown text (no markdown file on disk)."""

    _render_pdf(md_content, output_pdf_path)
